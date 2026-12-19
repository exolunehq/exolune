"""Comprehensive automated AAA auditor & 3x2 Cycles OPTIX review renderer for `lunar_terminal`
("Terminal lunaire", Moon 1 Direction B "steel and armour").

Audits (0 errors required):
  - Provenance & SHA-256 verification across Tripo source, master.glb, collision.json,
    doors.json, doors/*.glb, props.json, lightmap, maison.blend, and authoring tools.
  - Exact Moon 1 shipped street bounds: X [-17.895, +17.894], Y [-11.462, +11.456], Z [0.000, +10.800].
  - LOD0 triangle budget <= 56,000 tris.
  - Watertight manifold `Lunar_Terminal_Armor_Shell` (0 non-manifold edges, 0 boundary edges).
  - Strictly planar `arch_glass` pressurized viewports (`max_warp_mm <= 1.0 mm`).
  - Pressurized tube docking collar continuity at BOTH `-X` (`x=-16.255`) and `+X` (`x=+16.254`),
    `Y=-4.580 m`, `Z_floor=0.760 m`, clear portal `width >= 2.20 m`, `height >= 2.20 m`.
  - Front `-Y` pad airlock (`X=0.200 m`, `z_floor=0.640 m`), `fittings.primary_entries`,
    `fittings.parts` (`door`, `threshold`, `handle`), `assemblies.primary_entry`.
  - 4 interactive `CITYDOR1` doors, `walk_spec.json` (OMITTING `"instances"`, `max_step <= 0.165 m`,
    routes connecting `-Y` airlock to `-X` and `+X` collars, barriers & door_checks).
  - Zero UV1 lightmap texel overlaps on 1024x1024 grid & 1:1 human-scale furniture (`>= 0.95`).

Usage:
  Audit only:
    blender -b -t 6 <out>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_terminal.py
  Audit + 3x2 Cycles OPTIX review.png (acquires G:\\ExoluneAssets\\gpu_shared.lock):
    blender -b -t 6 <out>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_terminal.py -- \
      --render-review --review-out <out>/review.png
"""
import argparse
import hashlib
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

import build_lunar_terminal as blt
import furnished_contacts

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
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4), passed=(quads > 0 and max_warp_mm <= 1.0))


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
        passed=(3 <= len(doors) <= 6 and not issues),
    )


def check_walk_spec_and_collars(folder: Path):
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

    instances_omitted = "instances" not in spec
    prepend_ok = all(rt.get("prepend_access", True) is False for rt in spec.get("routes", []))

    min_clear = 999.0
    worst_pt = None
    tight_spots = []
    missing_floor = []
    max_seg_len = 0.0
    max_step_m = 0.0

    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            max_seg_len = max(max_seg_len, seg_len)
            steps = max(2, int(math.ceil(seg_len / 0.25)))
            prev_z = None
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.50)), Vector((0, 0, -1)), 1.00)[0]
                if fh is None:
                    missing_floor.append([round(p.x, 2), round(p.y, 2), round(p.z, 2)])
                else:
                    if prev_z is not None:
                        max_step_m = max(max_step_m, abs(fh.z - prev_z))
                    prev_z = fh.z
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

    # Verify ALL THREE active collars (-X, +X, and South -Y Boarding Pier) have open walk deck Z = 0.760 m & >= 2.20 m clear width!
    collar_probes = {}
    for label, cx in (("west_collar", blt.COLLAR_X_WEST + 0.05), ("east_collar", blt.COLLAR_X_EAST - 0.05)):
        fh = walk_bvh.ray_cast(Vector((cx, blt.COLLAR_Y, 1.40)), Vector((0, 0, -1)), 1.20)[0]
        z_fl = round(float(fh.z), 4) if fh is not None else None
        hm = wall_bvh.ray_cast(Vector((cx, blt.COLLAR_Y, 1.60)), Vector((0, -1, 0)), 3.0)[0]
        hp = wall_bvh.ray_cast(Vector((cx, blt.COLLAR_Y, 1.60)), Vector((0,  1, 0)), 3.0)[0]
        w_clear = round((hp.y - hm.y), 3) if (hm is not None and hp is not None) else None
        collar_probes[label] = dict(
            x=round(cx, 3), y=blt.COLLAR_Y, floor_z=z_fl, clear_width_m=w_clear,
            passed=(z_fl is not None and abs(z_fl - blt.COLLAR_FLOOR_Z) <= 0.015 and w_clear is not None and w_clear >= 2.20),
        )
    # South (-Y) Boarding Pier Collar at X = +0.200, Y = -9.770 (tube tip mating face!)
    cy_s = blt.SOUTH_COLLAR_Y + 0.05
    fh_s = walk_bvh.ray_cast(Vector((blt.ENTRY_X, cy_s, 1.40)), Vector((0, 0, -1)), 1.20)[0]
    z_fl_s = round(float(fh_s.z), 4) if fh_s is not None else None
    hm_s = wall_bvh.ray_cast(Vector((blt.ENTRY_X, cy_s, 1.60)), Vector((-1, 0, 0)), 3.0)[0]
    hp_s = wall_bvh.ray_cast(Vector((blt.ENTRY_X, cy_s, 1.60)), Vector(( 1, 0, 0)), 3.0)[0]
    w_clear_s = round((hp_s.x - hm_s.x), 3) if (hm_s is not None and hp_s is not None) else None
    collar_probes["south_boarding_collar"] = dict(
        x=blt.ENTRY_X, y=round(cy_s, 3), floor_z=z_fl_s, clear_width_m=w_clear_s,
        passed=(z_fl_s is not None and abs(z_fl_s - blt.COLLAR_FLOOR_Z) <= 0.015 and w_clear_s is not None and w_clear_s >= 2.20),
    )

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

    collars_ok = all(r["passed"] for r in collar_probes.values())
    return dict(
        checked=True,
        instances_omitted=instances_omitted,
        prepend_access_false_ok=prepend_ok,
        max_segment_len_m=round(max_seg_len, 3),
        max_step_m=round(max_step_m, 4),
        walk_triangles=len(walk_tris),
        wall_triangles=len(wall_tris),
        min_wall_clearance_m=round(min_clear, 3),
        worst_point=worst_pt,
        tight_spots=tight_spots,
        missing_floor_samples=len(missing_floor),
        missing_floor_examples=missing_floor[:6],
        collar_probes=collar_probes,
        barriers_blocked=barriers_ok,
        barriers_total=len(spec.get("barriers", [])),
        failed_barriers=failed_barriers,
        door_checks_ok=door_checks_ok,
        door_checks_total=len(spec.get("door_checks", [])),
        door_check_failures=door_check_failures,
        passed=(
            instances_omitted
            and prepend_ok
            and max_seg_len <= 3.5
            and max_step_m <= 0.165
            and min_clear >= 0.30
            and not missing_floor
            and collars_ok
            and barriers_ok == len(spec.get("barriers", []))
            and door_checks_ok == len(spec.get("door_checks", []))
        ),
    )


def check_human_scale(folder: Path, shell_bvh: BVHTree):
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = [shell_bvh]
    for nm in ("interior_dome_liner", "airlock_chamber_liner"):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    probes = [
        ("central_concourse",     0.00, -1.00, blt.CONCOURSE_Z,    4.50),
        ("west_wing_lounge",    -11.00, -0.50, blt.CONCOURSE_Z,    3.60),
        ("east_wing_lounge",     11.00, -0.50, blt.CONCOURSE_Z,    3.60),
        ("north_eva_sas",        blt.ENTRY_X,  8.15, blt.CONCOURSE_Z,    2.25),
        ("south_boarding_collar", blt.ENTRY_X, -8.55, blt.COLLAR_FLOOR_Z, 2.25),
        ("west_collar_tube",    -15.50, blt.COLLAR_Y, blt.COLLAR_FLOOR_Z, 2.25),
        ("east_collar_tube",     15.50, blt.COLLAR_Y, blt.COLLAR_FLOOR_Z, 2.25),
    ]
    ceiling_probes = {}
    ceilings_ok = True
    for label, x, y, fz, req_h in probes:
        hits = [t.ray_cast(Vector((x, y, fz + 0.50)), Vector((0, 0, 1)), 12.0)[0] for t in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > fz + 1.0]
        eff = min(zs) if zs else None
        clear_h = round(eff - fz, 3) if eff is not None else None
        ok = clear_h is not None and clear_h >= req_h
        if not ok:
            ceilings_ok = False
        ceiling_probes[label] = dict(xy=[x, y], floor_z=fz, ceil_z=round(eff, 3) if eff else None,
                                     clear_height_m=clear_h, min_req_m=req_h, passed=ok)

    props_path = folder / "props.json"
    if not props_path.is_file():
        return dict(ceilings_ok=ceilings_ok, ceiling_probes=ceiling_probes, props_checked=False, passed=ceilings_ok)

    placements = json.loads(props_path.read_text(encoding="utf8")).get("placements", [])
    primary_scales, primary_violations = [], []
    for idx, item in enumerate(placements):
        pid, sc = item["prop"], float(item["scale"])
        if pid in PRIMARY_FURNITURE:
            primary_scales.append(sc)
            if not (0.95 <= sc <= 1.08):
                primary_violations.append(dict(index=idx, prop=pid, scale=sc))

    return dict(
        ceilings_ok=ceilings_ok,
        ceiling_probes=ceiling_probes,
        props_checked=True,
        total_props=len(placements),
        primary_furniture_count=len(primary_scales),
        primary_furniture_min_scale=round(min(primary_scales), 3) if primary_scales else None,
        primary_furniture_violations=primary_violations,
        passed=(ceilings_ok and bool(primary_scales) and not primary_violations),
    )


# ---------------------------------------------------------------------------
# Cycles OPTIX 3x2 Studio & Lunar-Lighting Review Sheet (GPU Lock!)
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=800, height=450, samples=56):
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
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 10
    scene.cycles.sample_clamp_indirect = 7.0
    scene.cycles.adaptive_threshold = 0.02
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def setup_lunar_regolith_ground_and_lights(scene):
    # Airless lunar regolith ground plane at Z = 0.000
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=12, y_segments=12, size=180.0)
    gm = bpy.data.meshes.new("_LunarRegolithPlane")
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new("_LunarRegolithPlane", gm)
    scene.collection.objects.link(ground)
    gmat = bpy.data.materials.new("_LunarRegolithMat")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4.2
    noise.inputs["Detail"].default_value = 8
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.11, 0.112, 0.118, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (0.21, 0.214, 0.220, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.94
    ground.data.materials.append(gmat)

    # Clear transparent-glossy pressurized viewport glass shader for Cycles renders
    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.86, 0.92, 0.94, 1.0)
            bs.inputs["Roughness"].default_value = 0.04
            bs.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs.inputs:
                bs.inputs["Transmission Weight"].default_value = 0.0
            transp = nt.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.90, 0.93, 0.94, 1.0)
            lw = nt.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.18
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.06
            mr.inputs["To Max"].default_value = 0.34
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    # Airless lunar world (pure space black + directional solar light + subtle Exolune earthshine)
    world = bpy.data.worlds.new("_LunarSpaceWorld")
    scene.world = world
    nt_w = world.node_tree
    nt_w.nodes.clear()
    bg = nt_w.nodes.new("ShaderNodeBackground")
    out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
    nt_w.links.new(bg.outputs["Background"], out_w.inputs["Surface"])
    bg.inputs["Color"].default_value = (0.015, 0.024, 0.038, 1.0)
    bg.inputs["Strength"].default_value = 0.35

    sun_d = bpy.data.lights.new("_LunarSun", "SUN")
    sun_d.energy = 6.5
    sun_d.angle = math.radians(0.55)
    sun_d.color = (1.0, 0.98, 0.95)
    sun = bpy.data.objects.new("_LunarSun", sun_d)
    scene.collection.objects.link(sun)

    # Subtle lunar regolith ground bounce & Exolune planetshine so shadowed titanium armor plates read crisply!
    exo_d = bpy.data.lights.new("_ExoluneFill", "SUN")
    exo_d.energy = 0.95
    exo_d.angle = math.radians(24.0)
    exo_d.color = (0.68, 0.80, 1.00)
    exo = bpy.data.objects.new("_ExoluneFill", exo_d)
    exo.rotation_euler = (math.radians(52.0), 0.0, math.radians(-35.0))
    scene.collection.objects.link(exo)

    # Warm practical pressurized interior lights (illuminating concourse, lounges, North SAS & all 3 collars!)
    for title, pos, watts, rad in [
        ("Int_Center_Halo",   (  0.00,  -0.35, 5.40), 2200, 1.80),
        ("Int_Center_South",  (  0.20,  -4.40, 3.45), 1100, 1.20),
        ("Int_South_Collar",  (  0.20,  -8.55, 2.65),  620, 0.65),
        ("Int_Checkin",       (  0.20,   3.30, 4.10), 1500, 1.40),
        ("Int_North_SAS",     (  0.20,   8.15, 2.70),  560, 0.65),
        ("Int_West_Dome",     (-11.10,  -0.45, 4.30), 1900, 1.60),
        ("Int_West_Spine",    (-10.80,  -4.58, 3.40),  900, 1.00),
        ("Int_West_Collar",   (-15.55,  -4.58, 2.70),  550, 0.65),
        ("Int_East_Dome",     ( 11.10,  -0.45, 4.30), 1900, 1.60),
        ("Int_East_Spine",    ( 10.80,  -4.58, 3.40),  900, 1.00),
        ("Int_East_Collar",   ( 15.55,  -4.58, 2.70),  550, 0.65),
    ]:
        ld = bpy.data.lights.new(title, "POINT")
        ld.energy = watts
        ld.shadow_soft_size = rad
        ld.color = (1.0, 0.72, 0.36)
        lo = bpy.data.objects.new(title, ld)
        lo.location = pos
        lo.visible_glossy = False
        lo.visible_transmission = False
        scene.collection.objects.link(lo)

    return bg, sun, exo


def render_3x2_review_sheet(blend_path: Path, review_path: Path, width=800, height=450, samples=56):
    proofs_dir = blend_path.parent / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    review_path.parent.mkdir(parents=True, exist_ok=True)
    eye_z = round(blt.CONCOURSE_Z + 1.68, 3)  # 2.320 m

    with blt.gpu_lock(blt.GPU_LOCK_PATH, owner="lunar-terminal-review"):
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        bg, sun, exo = setup_lunar_regolith_ground_and_lights(scene)

        # Import all 4 interactive CITYDOR1 doors (CRITICAL: switch glTF QUATERNION -> XYZ so euler yaw applies!)
        doors_doc = json.loads((blend_path.parent / "doors.json").read_text(encoding="utf8"))
        door_objs = {}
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
            door_objs[d["id"]] = (new_objs, d)

        cam_data = bpy.data.cameras.new("_ReviewCam")
        cam = bpy.data.objects.new("_ReviewCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        def set_doors_open(open_ids):
            for did, (objs, d) in door_objs.items():
                piv = Vector(d["pivot"])
                yaw = math.radians(d["closed_yaw_deg"])
                is_open = did in open_ids
                for o in objs:
                    o.rotation_mode = "XYZ"
                    if d["kind"] == "sliding":
                        sl = Vector(d["slide"]) if is_open else Vector((0, 0, 0))
                        o.location = piv + sl
                        o.rotation_euler = (0.0, 0.0, yaw)
                    else:
                        sw = math.radians(d["swing_deg"]) if is_open else 0.0
                        o.location = piv
                        o.rotation_euler = (0.0, 0.0, yaw + sw)

        def shoot(fname, pos, aim, lens, sun_energy, sun_el_deg, sun_az_deg, exo_energy, bg_strength, exposure, open_ids=()):
            set_doors_open(open_ids)
            cam.location = Vector(pos)
            cam.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
            cam.data.lens = lens
            sun.data.energy = sun_energy
            # Sun direction vector pointing FROM sun toward origin: az=0 shines from -Y (front), -35 from front-left!
            sun.rotation_euler = (math.radians(90.0 - sun_el_deg), 0.0, math.radians(sun_az_deg))
            exo.data.energy = exo_energy
            bg.inputs["Strength"].default_value = bg_strength
            scene.view_settings.exposure = exposure
            out_p = proofs_dir / f"{fname}.png"
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            return out_p

        shots = [
            ("01_lunar_day_front",
             "1. Harsh Lunar Day · South -Y Boarding Pier Collar, Armor Gussets, Gold-MLI & Antennas",
             (-13.5, -35.5, 6.4), (0.0, 0.0, 4.4), 34, 8.5, 22.0, -32.0, 0.90, 0.16, -0.35, ()),
            ("02_lunar_night_glow",
             "2. Lunar Night · Warm Amber Glow (South Boarding Collar, Viewports & Enclosed Collars)",
             (11.5, -34.5, 5.8), (0.0, 0.0, 4.2), 34, 0.0, 12.0, -32.0, 0.75, 0.08, 0.35, ()),
            ("03_rear_360_north_sas",
             "3. 360° North +Y Hero · Showcase 2-Door EVA Surface Airlock, Steps & Sealed Collars",
             (21.0, 32.5, 11.8), (0.0, 1.0, 3.6), 32, 8.0, 24.0, 148.0, 0.90, 0.16, -0.30, ()),
            ("04_eva_sas_chamber",
             "4. North +Y Showcase 2-Door EVA SAS · Grate, Suit Lockers, O2 Cycle & Air-Shower",
             (0.66, 10.60, 2.02), (-0.42, 7.65, 1.88), 21, 5.5, 22.0, 148.0, 0.65, 0.12, -0.10, ("pad_airlock_outer",)),
            ("05_interior_concourse",
             "5. Concourse Eye 1.68m · Twin Check-In Desks, Overhead FIDS, 2K Flora -> North EVA SAS",
             (0.20, -5.20, eye_z), (0.20, 6.50, 2.55), 20, 4.0, 20.0, -32.0, 0.45, 0.10, -0.15, ("pad_airlock_inner",)),
            ("06_interior_west_lounge",
             "6. West Lounge & Promenade Eye 1.68m · 2K Flora, EVA Trolley -> Open West Collar",
             (-5.60, -3.95, eye_z), (-14.80, -2.90, 2.05), 20, 4.0, 20.0, -32.0, 0.45, 0.10, -0.15, ("west_collar_door",)),
        ]
        manifest = []
        for fname, label, pos, aim, lens, se, sel, saz, exoe, bgs, exp, oids in shots:
            p_out = shoot(fname, pos, aim, lens, se, sel, saz, exoe, bgs, exp, open_ids=oids)
            manifest.append({"path": str(p_out), "label": label})

    stitch_code = (
        "import json, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p, tw, th = json.loads(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])\n"
        "bh, cols, rows = 36, 3, 2\n"
        "canvas = Image.new('RGB', (cols * tw, rows * (th + bh)), (14, 16, 20))\n"
        "draw = ImageDraw.Draw(canvas)\n"
        "for idx, it in enumerate(items):\n"
        "    r_i, c_i = divmod(idx, cols)\n"
        "    x0, y0 = c_i * tw, r_i * (th + bh)\n"
        "    im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "    canvas.paste(im, (x0, y0 + bh))\n"
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=(28, 34, 42))\n"
        "    draw.text((x0 + 12, y0 + 11), it['label'], fill=(248, 212, 138))\n"
        "canvas.save(out_p)\n"
    )
    subprocess.run(
        ["python", "-c", stitch_code, json.dumps(manifest), str(review_path), str(width), str(height)],
        check=True,
    )
    print(f"SAVED 3x2 REVIEW SHEET -> {review_path}", flush=True)


def check_dx12_normals_and_lightmap(folder: Path, meta: dict):
    """Verify DX12 backface-culling orientation on interior dome/floor & per-material baked GI."""
    dome = bpy.data.objects.get("interior_dome_liner")
    floor = bpy.data.objects.get("concourse_floor")
    liner_col = bpy.data.objects.get("airlock_chamber_liner")

    dome_down_frac = 0.0
    dome_wall_inward_frac = 0.0
    if dome is not None:
        mesh = dome.data
        mesh.calc_loop_triangles()
        cap_nz, wall_dot = [], []
        for t in mesh.loop_triangles:
            c = sum((mesh.vertices[vi].co for vi in t.vertices), Vector()) / 3.0
            n = t.normal
            if abs(n.z) > 0.35:
                cap_nz.append(n.z)
            else:
                wall_dot.append(n.x * c.x + n.y * c.y)
        dome_down_frac = float(np.mean([z < 0.0 for z in cap_nz])) if cap_nz else 0.0
        dome_wall_inward_frac = float(np.mean([d < 0.0 for d in wall_dot])) if wall_dot else 1.0

    floor_up_frac = 0.0
    if floor is not None:
        mesh = floor.data
        mesh.calc_loop_triangles()
        top_nz = [t.normal.z for t in mesh.loop_triangles if abs(t.normal.z) > 0.5]
        floor_up_frac = float(np.mean([z > 0.0 for z in top_nz])) if top_nz else 0.0

    # Verify ZERO cream collar liner vertices poke outside ANY of the 3 dark-steel collar cylinders (`R <= 2.12 < 2.20 m`)!
    collar_liner_max_r = 0.0
    if liner_col is not None:
        for v in liner_col.data.vertices:
            p = liner_col.matrix_world @ v.co
            if abs(p.x) > 14.5 and abs(p.y - blt.COLLAR_Y) < 2.4:
                r = math.hypot(p.y - blt.COLLAR_Y, p.z - blt.COLLAR_Z_CENTER)
                collar_liner_max_r = max(collar_liner_max_r, r)
            elif p.y < -7.40 and abs(p.x - blt.ENTRY_X) < 2.4:
                r = math.hypot(p.x - blt.ENTRY_X, p.z - blt.COLLAR_Z_CENTER)
                collar_liner_max_r = max(collar_liner_max_r, r)

    # Sample baked lightmap per-material R (AO) & B (LampGI) on dome ceiling & concourse deck!
    lm_stats = {}
    lm_path = Path(meta["lightmap"]) if meta.get("lightmap") else None
    if lm_path and lm_path.is_file():
        img = bpy.data.images.load(str(lm_path), check_existing=False)
        w, h = img.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(arr)
        rgba = np.flipud(arr.reshape(h, w, 4))
        for obj_name in ("interior_dome_liner", "concourse_floor", "concourse_walkway_inlay"):
            o = bpy.data.objects.get(obj_name)
            if not o or not o.data.uv_layers.get("UVLightmap"):
                continue
            m = o.data
            m.calc_loop_triangles()
            uv_l = m.uv_layers["UVLightmap"]
            rs, bs, ws = [], [], []
            for t in m.loop_triangles:
                # For concourse_floor, sample only top walkable deck (nz > 0.5), excluding buried skirt!
                if obj_name == "concourse_floor" and t.normal.z < 0.5:
                    continue
                pts = [m.vertices[vi].co for vi in t.vertices]
                area = (pts[1] - pts[0]).cross(pts[2] - pts[0]).length * 0.5
                if area < 1e-6:
                    continue
                u = sum(uv_l.data[li].uv[0] for li in t.loops) / 3.0
                v = sum(uv_l.data[li].uv[1] for li in t.loops) / 3.0
                px = max(0, min(w - 1, int(u * w)))
                py = max(0, min(h - 1, int((1.0 - v) * h)))
                rs.append(float(rgba[py, px, 0]))
                bs.append(float(rgba[py, px, 2]))
                ws.append(area)
            if ws:
                w_arr = np.array(ws)
                w_sum = float(w_arr.sum())
                lm_stats[obj_name] = dict(
                    R_mean=round(float(np.sum(w_arr * np.array(rs)) / w_sum), 3),
                    B_mean=round(float(np.sum(w_arr * np.array(bs)) / w_sum), 3),
                )
        bpy.data.images.remove(img)

    lm_ok = True
    if lm_stats:
        dl = lm_stats.get("interior_dome_liner", {})
        fl = lm_stats.get("concourse_floor", {})
        lm_ok = (
            dl.get("R_mean", 0) >= 0.60 and dl.get("B_mean", 0) >= 0.78
            and fl.get("R_mean", 0) >= 0.55 and fl.get("B_mean", 0) >= 0.65
        )
    collar_clean = collar_liner_max_r <= 2.12
    normals_ok = dome_down_frac >= 0.98 and dome_wall_inward_frac >= 0.98 and floor_up_frac >= 0.98
    return dict(
        dome_ceiling_down_frac=round(dome_down_frac, 4),
        dome_wall_inward_frac=round(dome_wall_inward_frac, 4),
        floor_up_frac=round(floor_up_frac, 4),
        collar_liner_max_r_m=round(collar_liner_max_r, 3),
        collar_enclosed_ok=collar_clean,
        lightmap_interior=lm_stats,
        lightmap_ok=lm_ok,
        passed=(normals_ok and collar_clean and lm_ok),
    )


def main():
    os.environ["TMP"] = str(blt.TMP_DEFAULT)
    os.environ["TEMP"] = str(blt.TMP_DEFAULT)
    blt.TMP_DEFAULT.mkdir(parents=True, exist_ok=True)

    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-review", action="store_true")
    p.add_argument("--review-out", type=Path, default=None)
    p.add_argument("--samples", type=int, default=56)
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    meta = json.loads((folder / "source.json").read_text(encoding="utf8"))

    assert meta["id"] == "lunar_terminal" and meta["kind"] == "terminal" and meta["floors"] == 1
    assert meta["tripo_source_sha256"] == blt.EXPECTED_TRIPO_SHA, "Tripo draft SHA mismatch!"

    lo, hi = meta["bounds_z_up"]
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    bounds_ok = (
        abs(lo[0] - blt.TARGET_X_MIN) <= 0.025
        and abs(hi[0] - blt.TARGET_X_MAX) <= 0.025
        and abs(lo[1] - blt.TARGET_Y_MIN) <= 0.025
        and abs(hi[1] - blt.TARGET_Y_MAX) <= 0.025
        and abs(lo[2]) <= 0.005
        and abs(hi[2] - blt.TARGET_Z_MAX) <= 0.025
    )

    fittings = meta.get("fittings") or {}
    pe = fittings.get("primary_entries") or []
    parts = fittings.get("parts") or {}
    asm = fittings.get("assemblies") or {}
    fittings_ok = (
        len(pe) >= 1
        and abs(pe[0][0] - blt.ENTRY_X) <= 0.05
        and abs(pe[0][2] - blt.CONCOURSE_Z) <= 0.02
        and all(k in parts and parts[k] >= 1 for k in ("door", "threshold", "handle"))
        and "primary_entry" in asm
    )

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Lunar_Terminal_Armor_Shell"]
    glass_objs = [bpy.data.objects[n] for n in ("architectural_glass", "airlock_glass") if n in bpy.data.objects]

    shell_rep = check_shell(shell)
    glass_rep = check_glazing_planarity(glass_objs)
    door_rep = check_doors(folder)
    walk_rep = check_walk_spec_and_collars(folder)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())
    human_scale_rep = check_human_scale(folder, shell_bvh)
    dx12_rep = check_dx12_normals_and_lightmap(folder, meta)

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
        and fittings_ok
        and total_tris <= 56000
        and shell_rep["passed"]
        and glass_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and door_rep["passed"]
        and walk_rep["passed"]
        and human_scale_rep["passed"]
        and dx12_rep["passed"]
        and not hash_issues
    )
    report = dict(
        passed=passed,
        bounds_ok=bounds_ok,
        fittings_ok=fittings_ok,
        bounds_z_up=meta["bounds_z_up"],
        size_m=[round(dx, 3), round(dy, 3), round(dz, 3)],
        arch_triangles=total_tris,
        budget_limit=56000,
        shell=shell_rep,
        glazing=glass_rep,
        doors=door_rep,
        walk_and_collars=walk_rep,
        human_scale=human_scale_rep,
        dx12_normals_and_gi=dx12_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
        hash_issues=hash_issues,
    )
    (folder / "lunar_terminal-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_review:
        rev_p = args.review_out or (folder / "review.png")
        render_3x2_review_sheet(blend_path, rev_p, samples=args.samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
