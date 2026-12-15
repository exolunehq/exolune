"""Comprehensive automated geometry, strict spaceport bounds, 5-LOD PV, glazing planarity,
5 interactive `CITYDOR1` doors, UV1, walk-clearance, 1:1 human-scale auditor, and 4-panel
Cycles BEFORE/AFTER proof renderer for `space_terminal` (Lot E2).

Usage:
  Audit only:
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_space_terminal.py
  Audit + 4-panel Cycles BEFORE/AFTER proof sheet (acquires shared .gpu.lock):
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_space_terminal.py -- \
      --render-proofs --contact-sheet <path/to/space_terminal_proof.png>
"""
import argparse
import hashlib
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

import build_space_terminal as bst
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

LEGACY_MASTER_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/space_terminal/master.glb"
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
    "steel_frame_shelves_03",
    "outdoor_bistro_set",
    "custom_terrace_set",
    "side_table_01",
    "custom_solarpunk_bicycle",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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
    ratios = [1.0, 0.55, 0.30, 0.14, 0.06]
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
        if d.get("glb_sha256") != sha256_file(glb):
            issues.append(f"{d['id']}: GLB sha256 mismatch")
        zr = d.get("z_range", [0, 0])
        h = zr[1] - zr[0]
        if not (2.15 <= h <= 2.40):
            issues.append(f"{d['id']}: height {h:.3f} m outside [2.15, 2.40]")
    return dict(
        count=len(doors),
        ids=[d["id"] for d in doors],
        issues=issues,
        passed=(4 <= len(doors) <= 8 and not issues),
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
    max_seg_len = 0.0
    prepend_ok = all(rt.get("prepend_access", True) is False for rt in spec.get("routes", []))
    instances_ok = spec.get("instances") == [0]

    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            max_seg_len = max(max_seg_len, seg_len)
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
                        if abs(hit.z - probe.z) < 0.25 and d_xy < pt_min:
                            pt_min = d_xy
                if pt_min < min_clear:
                    min_clear = pt_min
                    worst_pt = [round(p.x, 3), round(p.y, 3), round(p.z, 3)]
                if pt_min < 0.36 and len(tight_spots) < 12:
                    tight_spots.append(dict(route=rt["name"], pt=[round(p.x, 2), round(p.y, 2), round(p.z, 2)], clear_m=round(pt_min, 3)))

    barriers_ok, failed_barriers = 0, []
    for bar in spec.get("barriers", []):
        f, t = Vector(bar["from"]), Vector(bar["to"])
        d = t - f
        blocked = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0] is not None
            for dz in (0.35, 0.85, 1.35)
        )
        if blocked:
            barriers_ok += 1
        else:
            failed_barriers.append(bar.get("name", "?"))

    # Also verify door_checks segments cross the matching door barrier in doors.json
    doors_doc = json.loads((folder / "doors.json").read_text(encoding="utf8"))
    door_by_id = {d["id"]: d for d in doors_doc.get("doors", [])}
    door_checks_ok = 0
    door_check_failures = []
    for dc in spec.get("door_checks", []):
        drec = door_by_id.get(dc["name"])
        if drec is None:
            door_check_failures.append(f"{dc['name']}: missing in doors.json")
            continue
        # 2D segment intersection between [from, to] and barrier [b0, b1]
        ax, ay = dc["from"][0], dc["from"][1]
        bx, by = dc["to"][0], dc["to"][1]
        cx, cy = drec["barrier"][0]
        dx, dy = drec["barrier"][1]
        def ccw(px, py, qx, qy, rx, ry):
            return (ry - py) * (qx - px) > (qy - py) * (rx - px)
        crosses = (ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy)) and (
            ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy)
        )
        # Also confirm open path is NOT blocked by static wall_tris!
        f_v, t_v = Vector(dc["from"]), Vector(dc["to"])
        dv = t_v - f_v
        static_hit = wall_bvh.ray_cast(Vector((f_v.x, f_v.y, f_v.z + 1.0)), dv.normalized(), dv.length)[0] is not None
        if crosses and not static_hit:
            door_checks_ok += 1
        else:
            door_check_failures.append(f"{dc['name']}: crosses={crosses} static_hit={static_hit}")

    return dict(
        checked=True,
        prepend_access_false_ok=prepend_ok,
        instances_zero_ok=instances_ok,
        max_segment_len_m=round(max_seg_len, 3),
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
        door_checks_ok=door_checks_ok,
        door_checks_total=len(spec.get("door_checks", [])),
        door_check_failures=door_check_failures,
        passed=(
            prepend_ok
            and instances_ok
            and max_seg_len <= 3.5
            and min_clear >= 0.30
            and not missing_floor
            and barriers_ok == len(spec.get("barriers", []))
            and door_checks_ok == len(spec.get("door_checks", []))
        ),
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
        ("l1_central_airside",   0.0, -7.0, bst.CONCOURSE_Z),
        ("l1_central_landside",  0.0,  7.0, bst.CONCOURSE_Z),
        ("l1_west_wing",       -20.4,  0.0, bst.CONCOURSE_Z),
        ("l1_east_wing",        20.4,  0.0, bst.CONCOURSE_Z),
        ("l2_obs_gallery",       0.0, -6.5, bst.FLOOR_2F_Z),
        ("l2_vip_lounge",        7.5,  0.0, bst.FLOOR_2F_Z),
    ]
    for label, x, y, fz in probes:
        hits = [t.ray_cast(Vector((x, y, fz + 1.0)), Vector((0, 0, 1)), 14.0)[0] for t in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > fz + 1.0]
        eff = min(zs) if zs else None
        clear_h = round(eff - fz, 3) if eff is not None else None
        ceiling_probes[label] = dict(xy=[x, y], floor_z=fz, ceil_z=round(eff, 3) if eff else None, clear_height_m=clear_h)

    clears = [r["clear_height_m"] for r in ceiling_probes.values()]
    ceilings_ok = all(c is not None and c >= 3.00 for c in clears)
    min_clear_h = min(c for c in clears if c is not None) if any(c is not None for c in clears) else 0.0
    stair_rise = round(bst.STAIR_RISE, 4)
    stair_ok = stair_rise <= 0.165

    props_path = folder / "props.json"
    if not props_path.is_file():
        return dict(
            ceilings_ok=ceilings_ok, min_ceiling_m=round(min_clear_h, 3), ceiling_probes=ceiling_probes,
            stair_rise_m=stair_rise, stair_ok=stair_ok, props_checked=False, passed=(ceilings_ok and stair_ok),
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
            if idx in inst_objs:
                pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in inst_objs[idx]], axis=0)
                z_bot, z_top = float(pts[:, 2].min()), float(pts[:, 2].max())
            else:
                z_bot, z_top = z_pos - 0.9515515 * sc, z_pos
            clear_m = z_bot - bst.CONCOURSE_Z
            cover = bst.FLOOR_2F_Z - z_top
            ok = (clear_m >= 2.35) and (cover >= 0.10) and (0.90 <= sc <= 1.02)
            rec = dict(index=idx, xy=[round(x, 2), round(y, 2)], scale=round(sc, 3),
                       bottom_above_floor_m=round(clear_m, 3), slab_cover_m=round(cover, 3), passed=ok)
            lamp_reports.append(rec)
            if not ok:
                lamp_violations.append(rec)

    return dict(
        ceilings_ok=ceilings_ok,
        min_ceiling_m=round(min_clear_h, 3),
        ceiling_probes=ceiling_probes,
        stair_rise_m=stair_rise,
        stair_ok=stair_ok,
        props_checked=True,
        total_props=len(placements),
        primary_furniture_count=len(primary_scales),
        primary_furniture_min_scale=round(min(primary_scales), 3) if primary_scales else None,
        primary_furniture_violations=primary_violations,
        pendant_lamps=lamp_reports,
        pendant_violations=lamp_violations,
        passed=(
            ceilings_ok
            and stair_ok
            and bool(primary_scales)
            and not primary_violations
            and bool(lamp_reports)
            and not lamp_violations
        ),
    )


# ---------------------------------------------------------------------------
# Cycles OPTIX 4-Panel BEFORE / AFTER Proof Sheet Renderer (GPU Lock!)
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=960, height=540, samples=56):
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


def setup_world_and_platform(scene):
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=8, y_segments=8, size=220.0)
    gm = bpy.data.meshes.new("_ProofApron")
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new("_ProofApron", gm)
    scene.collection.objects.link(ground)
    gmat = bpy.data.materials.new("_ProofPlatform")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.5
    noise.inputs["Detail"].default_value = 6
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (0.20, 0.21, 0.21, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.31, 0.30, 0.28, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.84
    ground.data.materials.append(gmat)

    world = bpy.data.worlds.new("_ProofSky")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_size = math.radians(1.6)
    sky.sun_rotation = math.radians(148.0)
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
            mul = nt.nodes.new("ShaderNodeMix")
            mul.data_type = "RGBA"
            mul.blend_type = "MULTIPLY"
            mul.inputs["Factor"].default_value = 1.0
            mul.inputs["B"].default_value = (0.32, 0.56, 1.00, 1.0)
            nt.links.new(tex.outputs["Color"], mul.inputs["A"])
            nt.links.new(mul.outputs["Result"], bs.inputs["Base Color"])
            bs.inputs["Metallic"].default_value = 0.38
            bs.inputs["Roughness"].default_value = 0.16
            if "Coat Weight" in bs.inputs:
                bs.inputs["Coat Weight"].default_value = 0.35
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

    # Warm practical spaceport concourse & vaulted dome lighting
    for title, pos, watts, rad in [
        ("L1_AirFoyer",   (  0.00,  -8.20, 3.65), 1400, 1.50),
        ("L1_Center",     (  0.00,   0.00, 3.65), 1400, 1.50),
        ("L1_LandFoyer",  (  0.00,   8.20, 3.65), 1400, 1.50),
        ("L1_WestWing",   (-20.40,   0.00, 6.80), 2800, 2.20),
        ("L1_WestAir",    (-19.50,  -6.50, 5.00), 1600, 1.60),
        ("L1_EastWing",   ( 20.40,   0.00, 6.80), 2800, 2.20),
        ("L1_EastAir",    ( 19.50,  -6.50, 5.00), 1600, 1.60),
        ("L2_AirObs",     (  0.00,  -6.50, 9.20), 2600, 2.00),
        ("L2_Center",     (  0.00,   1.80, 9.60), 2400, 2.00),
        ("L2_VIP",        (  7.60,   0.00, 8.20), 1800, 1.50),
        ("L1_GardW",      (-11.80,   0.00, 2.80),  850, 1.20),
        ("L1_GardE",      ( 11.80,   0.00, 2.80),  850, 1.20),
    ]:
        ld = bpy.data.lights.new(title, "POINT")
        ld.energy = watts
        ld.shadow_soft_size = rad
        ld.color = (1.0, 0.70, 0.36)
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
    bg.inputs["Strength"].default_value = 0.22 if sun_el < 5.0 else 0.70
    scene.view_settings.exposure = exposure
    scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)


def render_proof_contact_sheet(blend_path: Path, legacy_glb: Path, sheet_path: Path, width=960, height=540, samples=56):
    proofs_dir = blend_path.parent / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    eye_l1 = round(bst.CONCOURSE_Z + 1.68, 3)  # 1.920 m
    eye_l2 = round(bst.FLOOR_2F_Z + 1.68, 3)   # 6.330 m

    with bst.gpu_lock(bst.GPU_LOCK_PATH, owner="e2-space-terminal"):
        # 1. AFTER shots from furnished maison.blend
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        sky, bg = setup_world_and_platform(scene)
        setup_after_shaders_and_lights(scene)
        cam_data = bpy.data.cameras.new("_ProofCam")
        cam = bpy.data.objects.new("_ProofCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Temporarily import all 5 interactive doors (closed/visible in exterior hero shots)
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
            # Hero 4-panel proof shots:
            ("02_after_hero_dusk", "AFTER · Airside -Y Hero Dusk (3 PV Domes, Ribbons, FIDS & 2F Lounge)",
             (-16.0, -68.0, 8.2), (0.0, 0.0, 5.2), 36, 3.2, 148.0, 0.05),
            ("03_after_concourse", "AFTER · Ground Departure Concourse Eye 1.68m (Botanical Oasis, FIDS & Stair)",
             (-6.5, -10.8, eye_l1), (4.5, 4.5, 2.2), 20, 22.0, 148.0, -0.35),
            ("04_after_2f_lounge", "AFTER · 2F Panoramic Observation Gallery & VIP Lounge Eye 1.68m (Airside View)",
             (-5.8, 3.6, eye_l2), (2.2, -10.5, eye_l2 + 0.3), 20, 20.0, 148.0, -0.40),
            # Bonus diagnostic renders saved in proofs/ for full 360-degree audit:
            ("05_after_front_day", "AFTER · Airside -Y Full Elevation Day (64.7x48.3x13.0m)",
             (0.0, -72.0, 5.5), (0.0, 0.0, 5.2), 40, 26.0, 148.0, -1.30),
            ("06_after_aerial_pv", "AFTER · Aerial 3/4 (3 Coupled PV Crowns & Landside +Y Portal)",
             (32.0, 56.0, 32.0), (0.0, 0.0, 4.5), 34, 28.0, 142.0, -1.35),
            ("07_after_wing_fids", "AFTER · West Wing Concourse Eye 1.68m (FIDS Board, Botanical Island & Lounge)",
             (-12.8, -5.8, eye_l1), (-21.0, 1.5, eye_l1 + 0.4), 21, 22.0, 148.0, -0.35),
        ]
        rendered = {}
        for fname, label, pos, aim, lens, el, rot, exp in after_shots:
            p_out = proofs_dir / f"{fname}.png"
            shoot_cam(scene, cam, sky, bg, pos, aim, lens, el, rot, exp, p_out)
            rendered[fname] = (p_out, label)

        # 2. BEFORE shot from legacy delivery-04 master.glb (matching exact airside hero camera!)
        hst.clear_scene()
        bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=32)
        sky, bg = setup_world_and_platform(scene)
        cam_data = bpy.data.cameras.new("_BeforeCam")
        cam = bpy.data.objects.new("_BeforeCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        p_bef = proofs_dir / "01_before_hero.png"
        shoot_cam(scene, cam, sky, bg, (-16.0, -68.0, 8.2), (0.0, 0.0, 5.2), 36, 26.0, 148.0, -1.35, p_bef)
        rendered["01_before_hero"] = (p_bef, "BEFORE (Legacy Tripo) · Airside -Y Hero (Solid Blob, No Interior/Glass/PV)")

    # Compose crisp 2x2 (4-panel) labeled BEFORE vs AFTER proof sheet via system Python PIL!
    order = [
        "01_before_hero",     "02_after_hero_dusk",
        "03_after_concourse", "04_after_2f_lounge",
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
        "    bg = (118, 34, 34) if 'BEFORE' in it['label'] else (20, 94, 86)\n"
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=bg)\n"
        "    draw.text((x0 + 16, y0 + 12), it['label'], fill=(246, 249, 250))\n"
        "canvas.save(out_p)\n"
    )
    subprocess.run(
        ["python", "-c", stitch_code, json.dumps(manifest), str(sheet_path), str(width), str(height)],
        check=True,
    )
    print(f"SAVED 4-PANEL PROOF SHEET -> {sheet_path}", flush=True)

    # Also save 3-panel bonus diagnostic sheet (day front, aerial PV, west wing FIDS) in proofs/
    extra = ["05_after_front_day", "06_after_aerial_pv", "07_after_wing_fids"]
    extra_manifest = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in extra]
    extra_code = (
        "import json, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p, tw, th = json.loads(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])\n"
        "bh = 36\n"
        "canvas = Image.new('RGB', (tw * 3, th + bh), (18, 22, 26))\n"
        "draw = ImageDraw.Draw(canvas)\n"
        "for idx, it in enumerate(items):\n"
        "    x0 = idx * tw\n"
        "    im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "    canvas.paste(im, (x0, bh))\n"
        "    draw.rectangle([x0, 0, x0 + tw - 1, bh - 1], fill=(20, 94, 86))\n"
        "    draw.text((x0 + 12, 11), it['label'], fill=(246, 249, 250))\n"
        "canvas.save(out_p)\n"
    )
    subprocess.run(
        ["python", "-c", extra_code, json.dumps(extra_manifest), str(proofs_dir / "space_terminal_extra.png"), "720", "405"],
        check=True,
    )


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

    # Strict provenance & spaceport bounds checks
    assert meta["id"] == "space_terminal" and meta["kind"] == "terminal" and meta["floors"] == 2
    assert meta["tripo_source_sha256"] == bst.EXPECTED_TRIPO_SHA, "Tripo draft SHA mismatch!"
    lo, hi = meta["bounds_z_up"]
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    bounds_ok = (
        abs(lo[2]) <= 0.005
        and 12.70 <= hi[2] <= 13.30
        and 63.90 <= dx <= 65.50
        and 47.69 <= dy <= 48.89
    )

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Space_Terminal_Shell"]
    glass_objs = [bpy.data.objects[n] for n in ("architectural_glass", "balustrade_glass") if n in bpy.data.objects]

    shell_rep = check_shell(shell)
    glass_rep = check_glazing_planarity(glass_objs)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    door_rep = check_doors(folder)
    walk_rep = check_walk_spec_clearance(folder)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())
    human_scale_rep = check_human_scale(folder, shell_bvh)

    # Verify all file & tool hashes in source.json
    hash_issues = []
    if sha256_file(folder / "master.glb") != meta.get("master_sha256"):
        hash_issues.append("master.glb")
    for role in ("collision", "doors", "props", "lightmap"):
        if meta.get(role):
            if sha256_file(Path(meta[role])) != meta.get(role + "_sha256"):
                hash_issues.append(role)
    if meta.get("furnished_contacts"):
        if sha256_file(folder / "maison.blend") != meta["furnished_contacts"].get("blend_sha256"):
            hash_issues.append("maison.blend")
    for fname, digest in (meta.get("tools") or {}).items():
        if sha256_file(HERE / fname) != digest:
            hash_issues.append(f"tool:{fname}")

    passed = (
        bounds_ok
        and total_tris <= 59000
        and shell_rep["passed"]
        and glass_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and all(not r.get("errors") and r["min_clearance_mm"] >= 13.0 for r in pv_rep)
        and door_rep["passed"]
        and walk_rep["passed"]
        and human_scale_rep["passed"]
        and not hash_issues
    )
    report = dict(
        passed=passed,
        bounds_ok=bounds_ok,
        bounds_z_up=meta["bounds_z_up"],
        size_m=[round(dx, 3), round(dy, 3), round(dz, 3)],
        arch_triangles=total_tris,
        budget_limit=59000,
        shell=shell_rep,
        glazing=glass_rep,
        pv_5_lods=pv_rep,
        doors=door_rep,
        walk_clearance=walk_rep,
        human_scale=human_scale_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
        hash_issues=hash_issues,
    )
    (folder / "space_terminal-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_proofs:
        sheet = args.contact_sheet or (folder / "space_terminal_proof.png")
        render_proof_contact_sheet(blend_path, args.legacy_glb, sheet, samples=args.samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
