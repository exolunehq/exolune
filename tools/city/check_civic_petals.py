"""Comprehensive automated geometry, +/-5% envelope, 4-field 5-LOD PV, glazing planarity,
4 interactive `CITYDOR1` doors, UV1, walk-clearance + headroom (>= 2.25 m), 1:1 human-scale
auditor, and Cycles BEFORE/AFTER proof renderer for `civic_petals` (Lot D3).

Usage:
  Audit only:
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_civic_petals.py
  Audit + Cycles BEFORE/AFTER proof renders & compact (<400 KB) contact sheet (acquires gpu.lock):
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_civic_petals.py -- \
      --render-proofs --contact-sheet <path/to/civic_petals_proof.png>
"""
import argparse
import contextlib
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

import build_civic_petals as bcp
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

LEGACY_MASTER_DEFAULT = Path(
    r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/civic_petals/master.glb"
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


def check_shell(shell_obj, arch_objs):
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
    ceramic_users = [
        o.name for o in arch_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    sole_ceramic = (ceramic_users == [shell_obj.name])
    return dict(
        triangles=len(shell_obj.data.loop_triangles),
        components=comps,
        nonmanifold_edges=nonmanifold,
        boundary_edges=boundary,
        sole_ceramic_user=sole_ceramic,
        ceramic_users=ceramic_users,
        passed=(nonmanifold == 0 and boundary == 0 and sole_ceramic),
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
        passed=(len(doors) == 4 and not issues),
    )


def check_walk_spec_clearance(folder: Path, head_trees):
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
    min_headroom = 999.0
    worst_pt = None
    worst_head_pt = None
    tight_spots = []
    low_head_spots = []
    missing_floor = []
    max_seg_len = 0.0
    prepend_ok = all(rt.get("prepend_access", True) is True for rt in spec.get("routes", []))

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
                # Check overhead headroom (>= 2.25 m everywhere!)
                up_hits = [
                    t.ray_cast(Vector((p.x, p.y, p.z + 0.35)), Vector((0, 0, 1)), 12.0)[0]
                    for t in head_trees
                ]
                up_zs = [h.z - p.z for h in up_hits if h is not None and h.z > p.z + 0.36]
                if up_zs:
                    hd = min(up_zs)
                    if hd < min_headroom:
                        min_headroom = hd
                        worst_head_pt = [round(p.x, 3), round(p.y, 3), round(p.z, 3)]
                    if hd < 2.25 and len(low_head_spots) < 12:
                        low_head_spots.append(dict(pt=[round(p.x, 2), round(p.y, 2), round(p.z, 2)], headroom_m=round(hd, 3)))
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

    doors_doc = json.loads((folder / "doors.json").read_text(encoding="utf8"))
    door_by_id = {d["id"]: d for d in doors_doc.get("doors", [])}
    door_checks_ok = 0
    door_check_failures = []
    for dc in spec.get("door_checks", []):
        drec = door_by_id.get(dc["name"])
        if drec is None:
            door_check_failures.append(f"{dc['name']}: missing in doors.json")
            continue
        ax, ay = dc["from"][0], dc["from"][1]
        bx, by = dc["to"][0], dc["to"][1]
        cx, cy = drec["barrier"][0]
        dx, dy = drec["barrier"][1]
        def ccw(px, py, qx, qy, rx, ry):
            return (ry - py) * (qx - px) > (qy - py) * (rx - px)
        crosses = (ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy)) and (
            ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy)
        )
        f_v, t_v = Vector(dc["from"]), Vector(dc["to"])
        dv = t_v - f_v
        static_hit = wall_bvh.ray_cast(Vector((f_v.x, f_v.y, f_v.z + 1.0)), dv.normalized(), dv.length)[0] is not None
        if crosses and not static_hit:
            door_checks_ok += 1
        else:
            door_check_failures.append(f"{dc['name']}: crosses={crosses} static_hit={static_hit}")

    return dict(
        checked=True,
        prepend_access_true_ok=prepend_ok,
        max_segment_len_m=round(max_seg_len, 3),
        walk_triangles=len(walk_tris),
        wall_triangles=len(wall_tris),
        min_wall_clearance_m=round(min_clear, 3),
        worst_point=worst_pt,
        tight_spots=tight_spots,
        min_headroom_m=round(min_headroom, 3),
        worst_headroom_pt=worst_head_pt,
        low_head_spots=low_head_spots,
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
            and max_seg_len <= 3.5
            and min_clear >= 0.30
            and min_headroom >= 2.25
            and not missing_floor
            and barriers_ok == len(spec.get("barriers", []))
            and door_checks_ok == len(spec.get("door_checks", []))
        ),
    )


def check_human_scale(folder: Path, shell_bvh: BVHTree):
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = [shell_bvh]
    for nm in ("mezzanine_fascia", "petal_timber_soffits"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    ceiling_probes = {}
    probes = [
        ("l0_library_center",  bcp.LIB_CX, -1.0, bcp.GROUND_Z),
        ("l0_assembly_center", bcp.ASM_CX, -1.0, bcp.GROUND_Z),
        ("l1_library_center",  bcp.LIB_CX, -1.0, bcp.MEZZ_FLOOR_Z),
        ("l1_assembly_center", bcp.ASM_CX, -1.0, bcp.MEZZ_FLOOR_Z),
        ("l1_mezz_bridge",     0.0,         2.6, bcp.MEZZ_FLOOR_Z),
    ]
    for label, x, y, fz in probes:
        hits = [t.ray_cast(Vector((x, y, fz + 0.8)), Vector((0, 0, 1)), 12.0)[0] for t in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > fz + 1.0]
        eff = min(zs) if zs else None
        clear_h = round(eff - fz, 3) if eff is not None else None
        ceiling_probes[label] = dict(xy=[x, y], floor_z=fz, ceil_z=round(eff, 3) if eff else None, clear_height_m=clear_h)

    clears = [r["clear_height_m"] for r in ceiling_probes.values()]
    ceilings_ok = all(c is not None and c >= 3.00 for c in clears)
    min_clear_h = min(c for c in clears if c is not None) if any(c is not None for c in clears) else 0.0
    stair_rise = round(bcp.STAIR_RISE, 4)
    stair_ok = (stair_rise <= 0.160 and bcp.STAIR_TREAD >= 0.340)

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
            is_l1 = z_pos > bcp.MEZZ_FLOOR_Z + 1.0
            fl_z = bcp.MEZZ_FLOOR_Z if is_l1 else bcp.GROUND_Z
            clear_m = z_bot - fl_z
            if not is_l1:
                cover = bcp.MEZZ_FLOOR_Z - z_top
            else:
                # 5-point outer roof skin check across r=0.08 m rose
                rzs = []
                for ox, oy in ((0.0, 0.0), (0.08, 0.0), (-0.08, 0.0), (0.0, 0.08), (0.0, -0.08)):
                    hr = shell_bvh.ray_cast(Vector((x + ox, y + oy, 14.0)), Vector((0, 0, -1)), 12.0)[0]
                    if hr is not None:
                        rzs.append(float(hr.z))
                cover = (min(rzs) - z_top) if rzs else -1.0
            ok = (clear_m >= 2.35) and (cover >= 0.12) and (0.90 <= sc <= 1.02)
            rec = dict(
                index=idx, level=(1 if is_l1 else 0), xy=[round(x, 2), round(y, 2)], scale=round(sc, 3),
                bottom_above_floor_m=round(clear_m, 3), cover_m=round(cover, 3), passed=ok,
            )
            lamp_reports.append(rec)
            if not ok:
                lamp_violations.append(rec)

    return dict(
        ceilings_ok=ceilings_ok,
        min_ceiling_m=round(min_clear_h, 3),
        ceiling_probes=ceiling_probes,
        stair_rise_m=stair_rise,
        stair_tread_m=bcp.STAIR_TREAD,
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
# Cycles OPTIX Proof Renderer & Compact (<400 KB) Contact Sheet Builder
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=960, height=540, samples=48, device="CPU"):
    scene.render.engine = "CYCLES"
    if device.upper() == "GPU":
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
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = (device.upper() == "GPU")
    if hasattr(scene.cycles, "denoising_input_passes"):
        scene.cycles.denoising_input_passes = "RGB_ALBEDO"
    scene.render.use_simplify = True
    if hasattr(scene.cycles, "texture_limit_render"):
        scene.cycles.texture_limit_render = "1024"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 5
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.sample_clamp_indirect = 7.0
    scene.cycles.adaptive_threshold = 0.025
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def setup_world_and_platform(scene):
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=8, y_segments=8, size=180.0)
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
    ramp.color_ramp.elements[0].color = (0.24, 0.24, 0.22, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.36, 0.34, 0.31, 1.0)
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
            mul = nt.nodes.new("ShaderNodeMix")
            mul.data_type = "RGBA"
            mul.blend_type = "MULTIPLY"
            mul.inputs["Factor"].default_value = 1.0
            mul.inputs["B"].default_value = (0.14, 0.42, 0.98, 1.0)
            nt.links.new(tex.outputs["Color"], mul.inputs["A"])
            nt.links.new(mul.outputs["Result"], bs.inputs["Base Color"])
            bs.inputs["Metallic"].default_value = 0.42
            bs.inputs["Roughness"].default_value = 0.14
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
            mr.inputs["To Max"].default_value = 0.34
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    # Warm civic library, assembly & grand amphitheater lighting (balanced for rich wood contrast under AgX!)
    for title, pos, watts, rad in [
        ("L0_LibF",   (-11.6, -4.4, 3.10),  760, 1.25),
        ("L0_LibB",   (-11.6,  2.8, 3.10),  920, 1.30),
        ("L1_LibF",   (-11.6, -3.8, 6.75),  880, 1.45),
        ("L1_LibB",   (-11.6,  2.8, 6.75),  920, 1.40),
        ("L0_AsmF",   ( 11.6, -4.4, 3.10),  760, 1.25),
        ("L0_AsmB",   ( 11.6,  2.8, 3.10),  980, 1.35),
        ("L1_AsmF",   ( 11.6, -3.8, 6.50),  860, 1.40),
        ("L1_AsmB",   ( 11.6,  2.8, 6.50),  840, 1.35),
        ("Atrium_St", (  0.0, -4.2, 6.60), 1150, 1.90),
        ("Atrium_Br", (  0.0,  2.6, 8.20), 1300, 2.00),
    ]:
        ld = bpy.data.lights.new(title, "POINT")
        ld.energy = watts
        ld.shadow_soft_size = rad
        ld.color = (1.0, 0.70, 0.34)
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
    bg.inputs["Strength"].default_value = 0.24 if sun_el < 6.0 else 0.72
    scene.view_settings.exposure = exposure
    scene.render.filepath = str(out_path)
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as exc:
        if scene.cycles.device != "CPU":
            print(f"  [Cycles GPU fallback -> CPU] {exc}", flush=True)
            scene.cycles.device = "CPU"
            if hasattr(scene.cycles, "denoising_use_gpu"):
                scene.cycles.denoising_use_gpu = False
            bpy.ops.render.render(write_still=True)
        else:
            raise


def render_proof_contact_sheet(blend_path: Path, legacy_glb: Path, sheet_path: Path, width=800, height=450, samples=40, device="CPU"):
    revue_dir = blend_path.parent / "revue"
    revue_dir.mkdir(parents=True, exist_ok=True)
    sheet_path.parent.mkdir(parents=True, exist_ok=True)

    eye_l0 = round(bcp.GROUND_Z + 1.68, 3)     # 1.800 m
    eye_l1 = round(bcp.MEZZ_FLOOR_Z + 1.68, 3) # 5.560 m

    lock_ctx = bcp.gpu_lock(bcp.GPU_LOCK_PATH, owner="d3-civic-petals") if device.upper() == "GPU" else contextlib.nullcontext()
    with lock_ctx:
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples, device=device)
        sky, bg = setup_world_and_platform(scene)
        setup_after_shaders_and_lights(scene)
        cam_data = bpy.data.cameras.new("_ProofCam")
        cam = bpy.data.objects.new("_ProofCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Temporarily import all 4 interactive doors for realistic exterior/interior renders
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
            # Exact front -Y elevation matching civic_petals-clean.png!
            ("02_after_hero_day", "AFTER · -Y Front Elevation Day (4 PV Petals & Oculi)",
             (0.0, -45.0, 5.2), (0.0, 0.0, 4.9), 44, 24.0, 146.0, -1.52),
            ("03_after_hero_dusk", "AFTER · -Y Dusk Hero (Amber LED Coves & Amphitheater)",
             (-10.5, -42.0, 5.6), (0.0, 0.0, 4.9), 40, 3.6, 146.0, -0.10),
            ("04_after_amphitheater_mezz", "AFTER · Amphitheater & Mezzanine Eye 1.68m (Sky Oculi)",
             (-3.4, -10.8, eye_l0 + 0.3), (1.8, 2.2, 5.6), 21, 22.0, 146.0, -0.95),
            ("05_after_library_interior", "AFTER · Library Wing L0 Eye 1.68m (Bookshelves & Study)",
             (-8.6, -5.8, eye_l0), (-12.5, 4.2, eye_l0 + 0.35), 21, 22.0, 146.0, -0.72),
            ("06_after_assembly_interior", "AFTER · Assembly Wing L0 Eye 1.68m (Council & Mural)",
             (9.2, -5.6, eye_l0), (12.4, 4.5, eye_l0 + 0.25), 21, 22.0, 146.0, -0.72),
            ("07_after_aerial_pv", "AFTER · Aerial 3/4 (4 Coupled PV Crowns & Sky Oculi)",
             (-22.0, -34.0, 24.5), (0.0, 0.5, 4.5), 34, 26.0, 142.0, -1.52),
        ]
        rendered = {}
        for fname, label, pos, aim, lens, el, rot, exp in after_shots:
            p_out = revue_dir / f"{fname}.png"
            shoot_cam(scene, cam, sky, bg, pos, aim, lens, el, rot, exp, p_out)
            rendered[fname] = (p_out, label)

        # BEFORE shot from legacy delivery-04 master.glb (matching exact -Y front elevation!)
        hst.clear_scene()
        bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=max(16, samples // 2), device=device)
        sky, bg = setup_world_and_platform(scene)
        cam_data = bpy.data.cameras.new("_BeforeCam")
        cam = bpy.data.objects.new("_BeforeCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        p_bef = revue_dir / "01_before_hero.png"
        shoot_cam(scene, cam, sky, bg, (0.0, -45.0, 5.2), (0.0, 0.0, 4.9), 44, 24.0, 146.0, -1.52, p_bef)
        rendered["01_before_hero"] = (p_bef, "BEFORE (Legacy Tripo) · Closed Shell, Non-Walkable")

    # Stitch compact (<400 KB!) 2x2 hero contact sheet PNG into sheet_path + full 3x2 review sheet in revue/
    order_compact = [
        "01_before_hero",         "02_after_hero_day",
        "03_after_hero_dusk",     "05_after_library_interior",
    ]
    manifest_compact = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in order_compact]
    stitch_compact = (
        "import json, os, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p = json.loads(sys.argv[1]), sys.argv[2]\n"
        "for tw, th, colors in ((520, 292, 256), (480, 270, 224), (440, 248, 192)):\n"
        "    bh, cols, rows = 28, 2, 2\n"
        "    canvas = Image.new('RGB', (cols * tw, rows * (th + bh)), (18, 22, 26))\n"
        "    draw = ImageDraw.Draw(canvas)\n"
        "    for idx, it in enumerate(items):\n"
        "        r_i, c_i = divmod(idx, cols)\n"
        "        x0, y0 = c_i * tw, r_i * (th + bh)\n"
        "        im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "        canvas.paste(im, (x0, y0 + bh))\n"
        "        bg = (118, 34, 34) if 'BEFORE' in it['label'] else (20, 94, 86)\n"
        "        draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=bg)\n"
        "        draw.text((x0 + 10, y0 + 8), it['label'][:64], fill=(246, 249, 250))\n"
        "    q = canvas.quantize(colors=colors, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.FLOYDSTEINBERG)\n"
        "    q.save(out_p, format='PNG', optimize=True)\n"
        "    sz = os.path.getsize(out_p)\n"
        "    if sz < 395 * 1024:\n"
        "        print(f'COMPACT CONTACT SHEET: {out_p} ({sz/1024:.1f} KB, {cols*tw}x{rows*(th+bh)}, {colors}c)')\n"
        "        break\n"
    )
    subprocess.run(["python", "-c", stitch_compact, json.dumps(manifest_compact), str(sheet_path)], check=True)

    # Full 3x2 diagnostic review sheet in revue/
    order_full = [
        "02_after_hero_day",       "03_after_hero_dusk",          "07_after_aerial_pv",
        "04_after_amphitheater_mezz", "05_after_library_interior", "06_after_assembly_interior",
    ]
    manifest_full = [{"path": str(rendered[k][0]), "label": rendered[k][1]} for k in order_full]
    stitch_full = (
        "import json, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p, tw, th = json.loads(sys.argv[1]), sys.argv[2], 640, 360\n"
        "bh, cols, rows = 30, 3, 2\n"
        "canvas = Image.new('RGB', (cols * tw, rows * (th + bh)), (18, 22, 26))\n"
        "draw = ImageDraw.Draw(canvas)\n"
        "for idx, it in enumerate(items):\n"
        "    r_i, c_i = divmod(idx, cols)\n"
        "    x0, y0 = c_i * tw, r_i * (th + bh)\n"
        "    im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "    canvas.paste(im, (x0, y0 + bh))\n"
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=(20, 94, 86))\n"
        "    draw.text((x0 + 10, y0 + 9), it['label'][:72], fill=(246, 249, 250))\n"
        "canvas.save(out_p)\n"
    )
    subprocess.run(["python", "-c", stitch_full, json.dumps(manifest_full), str(revue_dir / "civic_petals_full_review.png")], check=True)
    print(f"SAVED FULL REVIEW SHEET -> {revue_dir / 'civic_petals_full_review.png'}", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-proofs", action="store_true")
    p.add_argument("--contact-sheet", type=Path, default=None)
    p.add_argument("--legacy-glb", type=Path, default=LEGACY_MASTER_DEFAULT)
    p.add_argument("--samples", type=int, default=40)
    p.add_argument("--device", default="CPU", choices=("CPU", "GPU"))
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    meta = json.loads((folder / "source.json").read_text(encoding="utf8"))

    # Strict provenance & +/-5% envelope checks
    assert meta["id"] == "civic_petals" and meta["kind"] == "civic" and meta["floors"] == 2
    assert meta["tripo_source_sha256"] == bcp.EXPECTED_TRIPO_SHA, "Tripo draft SHA mismatch!"
    lo, hi = meta["bounds_z_up"]
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    bounds_ok = (
        abs(lo[2]) <= 0.005
        and 34.47 <= dx <= 38.10
        and 27.36 <= dy <= 30.24
        and 11.40 <= hi[2] <= 12.60
    )

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)
    budget_ok = (bcp.BUDGET_MIN_TRIS <= total_tris <= bcp.BUDGET_MAX_TRIS)

    shell = bpy.data.objects["Civic_Petals_Shell"]
    glass_objs = [bpy.data.objects[n] for n in ("architectural_glass", "mezzanine_balustrade_glass") if n in bpy.data.objects]

    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell, deps)
    head_trees = [shell_bvh]
    for nm in ("mezzanine_fascia", "petal_timber_soffits"):
        o = bpy.data.objects.get(nm)
        if o:
            head_trees.append(BVHTree.FromObject(o, deps))

    shell_rep = check_shell(shell, arch_objs)
    glass_rep = check_glazing_planarity(glass_objs)
    pv_rep = check_pv_5_lods(shell, meta["roof_laminate"])
    door_rep = check_doors(folder)
    walk_rep = check_walk_spec_clearance(folder, head_trees)
    human_scale_rep = check_human_scale(folder, shell_bvh)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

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
        and budget_ok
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
        budget_range=[bcp.BUDGET_MIN_TRIS, bcp.BUDGET_MAX_TRIS],
        budget_ok=budget_ok,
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
    (folder / "civic_petals-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_proofs:
        sheet = args.contact_sheet or (folder / "revue" / "civic_petals_proof.png")
        render_proof_contact_sheet(blend_path, args.legacy_glb, sheet, samples=args.samples, device=args.device)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
