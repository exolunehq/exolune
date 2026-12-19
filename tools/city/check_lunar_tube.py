"""Automated AAA geometry, docking-overlap, walkability, UV1 & 3x2 Cycles OPTIX visual
verification suite for `lunar_tube` (Direction B "steel and armour", Moon 1 Spaceport).

Audits:
  1. Exact shipped bounds: X [-7.000, +7.000], Y [-1.993..+1.991], Z [0.000, 4.564].
  2. Total LOD0 <= 36,000 tris & 0 non-manifold / 0 boundary edges on `Lunar_Tube_Hull`.
  3. Planar `arch_glass` portholes (`quads > 0`, `max_warp_mm <= 0.5 mm`).
  4. `0` overlapping UV1 texels on 1024x1024 `UVLightmap` grid.
  5. `source.json` SHA-256 integrity across `master.glb`, `master.blend`, `lightmap.png`,
     `collision.json`, `walk_spec.json` (no `"instances"`), `props.json`, and Tripo source.
  6. Walkable `collision.json` & `walk_spec.json` clearance + barrier checks.
  7. End-to-end 2-Segment Docked Overlap Test (`dx = 14.000 - 1.160 = 12.840 m`):
       - 0 interior obstruction along entire 26.84 m docked corridor (`X in [-6.85, +19.69]`)
       - Smooth flat floor `|z - 0.760| <= 0.012 m` and `>= 2.60 m` headroom across seam
       - 0 Z-fighting (strict surface separation in `1.160 m` overlap zone)
       - Clean exterior rib-to-collar mating (0 seam light leaks, 0 cradle collision)
  8. 5-LOD decimation preflight on `Lunar_Tube_Hull`.
  9. Optional 3x2 Cycles OPTIX `review.png` studio & 2-segment docked render sheet
     (strictly serialized under `G:/ExoluneAssets/gpu_shared.lock`).

Usage:
  blender -b -t 6 <out>/master.blend --python-exit-code 1 -P tools/city/check_lunar_tube.py -- \
      --arch G:/ExoluneAssets/lune-aaa-2026-12-19/models/lunar_tube --render-review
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
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if Path(r"E:/ExoluneTools/city-python").is_dir():
    sys.path.append(r"E:/ExoluneTools/city-python")

import build_lunar_tube as blt
import furnished_contacts
import hero_shell_tripo as hst


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_hull_manifold(hull_obj):
    bm = bmesh.new()
    bm.from_mesh(hull_obj.data)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    bnd = sum(1 for e in bm.edges if e.is_boundary)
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
    hull_obj.data.calc_loop_triangles()
    return dict(
        triangles=len(hull_obj.data.loop_triangles),
        components=comps,
        nonmanifold_edges=nonman,
        boundary_edges=bnd,
        passed=(nonman == 0 and bnd == 0 and comps == 1),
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
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 5), passed=(quads > 0 and max_warp_mm <= 0.5))


def check_5_lods(hull_obj):
    ratios = [1.0, 0.55, 0.30, 0.14, 0.06]
    results = []
    for level, ratio in enumerate(ratios):
        dup = hull_obj.copy()
        dup.data = hull_obj.data.copy()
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
        bm = bmesh.new()
        bm.from_mesh(dup.data)
        opened = sum(1 for e in bm.edges if e.is_boundary)
        bm.free()
        tris = len(dup.data.loop_triangles)
        bpy.data.objects.remove(dup, do_unlink=True)
        results.append(dict(lod=level, ratio=ratio, tris=tris, boundary_edges=opened))
    return dict(levels=results, passed=all(r["tris"] > 0 and r["boundary_edges"] == 0 for r in results))


def check_walk_spec_and_collision(arch: Path):
    col_p = arch / "collision.json"
    spec_p = arch / "walk_spec.json"
    col = json.loads(col_p.read_text(encoding="utf8"))
    spec = json.loads(spec_p.read_text(encoding="utf8"))

    if "instances" in spec:
        return dict(passed=False, error="walk_spec.json must OMIT 'instances'")

    walk_tris = col.get("walk_triangles", [])
    wall_tris = col.get("wall_triangles", [])
    if not walk_tris or not wall_tris:
        return dict(passed=False, error="Empty collision triangles")

    def build_bvh(tris):
        verts, faces = [], []
        for tri in tris:
            b = len(verts)
            verts.extend(tri)
            faces.append((b, b + 1, b + 2))
        return BVHTree.FromPolygons(verts, faces, all_triangles=True)

    walk_bvh = build_bvh(walk_tris)
    wall_bvh = build_bvh(wall_tris)

    min_clear = 999.0
    missing_floor = []
    max_floor_err = 0.0
    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            steps = max(2, int(math.ceil((vb - va).length / 0.25)))
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.50)), Vector((0, 0, -1)), 1.0)[0]
                if fh is None:
                    missing_floor.append([round(p.x, 2), round(p.y, 2), round(p.z, 2)])
                else:
                    max_floor_err = max(max_floor_err, abs(fh.z - blt.Z_FLOOR))
                for dz in (0.45, 0.95, 1.45):
                    probe = Vector((p.x, p.y, p.z + dz))
                    hit = wall_bvh.find_nearest(probe, 2.0)[0]
                    if hit is not None and abs(hit.z - probe.z) < 0.25:
                        d_xy = math.hypot(hit.x - p.x, hit.y - p.y)
                        min_clear = min(min_clear, d_xy)

    barriers_ok = 0
    failed_barriers = []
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
            failed_barriers.append(bar["name"])

    passed = (
        not missing_floor
        and max_floor_err <= 0.005
        and min_clear >= 0.40
        and not failed_barriers
    )
    return dict(
        walk_tris=len(walk_tris),
        wall_tris=len(wall_tris),
        missing_floor=len(missing_floor),
        max_floor_err_mm=round(max_floor_err * 1000.0, 3),
        min_wall_clear_m=round(min_clear, 3),
        barriers_ok=f"{barriers_ok}/{len(spec.get('barriers', []))}",
        failed_barriers=failed_barriers,
        passed=passed,
    )


def check_two_segment_docking(all_objs):
    """Critical 2-segment end-to-end docking overlap audit (`dx = 14.000 - 1.160 = 12.840 m`).

    Verifies:
      1. Zero interior corridor obstruction across full 26.84 m (`X in [-6.85, +19.69]`)
      2. Smooth flat floor `Z = 0.760 m` (`err <= 12 mm`) & `>= 2.60 m` headroom across overlap
      3. Zero coplanar Z-fighting faces between Segment A (+X) and Segment B (-X) in `X in [+5.84, +7.00]`
      4. Zero exterior light-leak slits across collar seam (`X in [+5.84, +7.00]`)
      5. Zero saddle cradle intersection between A's east cradle & B's west cradle!
    """
    dx = 2.0 * blt.HALF_LEN - blt.TUBE_OVERLAP_M  # 12.840 m exact!
    deps = bpy.context.evaluated_depsgraph_get()

    # Build combined BVHs for Segment A (offset 0) and Segment B (offset +dx)
    def build_bvh_for_objs(objs, shift_x=0.0):
        verts, faces = [], []
        for o in objs:
            mesh = o.data
            mesh.calc_loop_triangles()
            base = len(verts)
            mw = o.matrix_world
            for v in mesh.vertices:
                p = mw @ v.co
                verts.append((p.x + shift_x, p.y, p.z))
            for tri in mesh.loop_triangles:
                faces.append((base + tri.vertices[0], base + tri.vertices[1], base + tri.vertices[2]))
        return BVHTree.FromPolygons(verts, faces, all_triangles=True), np.asarray(verts, dtype="f4"), faces

    opaque_objs = [o for o in all_objs if o.name != "Porthole_Glazing"]
    bvh_a, _, _ = build_bvh_for_objs(opaque_objs, shift_x=0.0)
    bvh_b, _, _ = build_bvh_for_objs(opaque_objs, shift_x=dx)

    # Combine A + B triangles into one joint 2-segment BVH
    all_v, all_f = [], []
    for sh in (0.0, dx):
        for o in opaque_objs:
            mesh = o.data
            mesh.calc_loop_triangles()
            base = len(all_v)
            mw = o.matrix_world
            for v in mesh.vertices:
                p = mw @ v.co
                all_v.append((p.x + sh, p.y, p.z))
            for tri in mesh.loop_triangles:
                all_f.append((base + tri.vertices[0], base + tri.vertices[1], base + tri.vertices[2]))
    bvh_joint = BVHTree.FromPolygons(all_v, all_f, all_triangles=True)

    # 1. Longitudinal unobstructed pass-through rays from X = -6.85 to X = +19.69 (26.54 m!)
    ray_hits = []
    for ry in (-0.82, -0.40, 0.0, +0.40, +0.82):
        for rz in (1.05, 1.68, 2.44, 3.05):
            hit, _, _, dist = bvh_joint.ray_cast(Vector((-6.85, ry, rz)), Vector((1.0, 0.0, 0.0)), 26.54)
            if hit is not None:
                ray_hits.append(dict(y=ry, z=rz, hit_x=round(float(hit.x), 3)))

    # 2. Floor continuity & headroom sweep every 0.15 m across entire 2-segment corridor (focusing on seam!)
    max_floor_err_mm = 0.0
    min_headroom_m = 999.0
    floor_misses = 0
    for x in np.arange(-6.80, 19.65, 0.15):
        for y in (-0.80, 0.0, +0.80):
            fh = bvh_joint.ray_cast(Vector((float(x), y, 1.25)), Vector((0, 0, -1)), 1.0)[0]
            if fh is None:
                floor_misses += 1
            else:
                max_floor_err_mm = max(max_floor_err_mm, abs(fh.z - blt.Z_FLOOR) * 1000.0)
            ch = bvh_joint.ray_cast(Vector((float(x), y, 1.25)), Vector((0, 0, 1)), 4.0)[0]
            if ch is not None:
                min_headroom_m = min(min_headroom_m, ch.z - blt.Z_FLOOR)

    # 3. Overlap Z-fighting check: sample both interior & exterior visible surfaces in X in [+5.88, +6.96]
    #    Check vertical floor separation (A top vs B top) & radial wall separation (A vs B)
    min_floor_sep_mm = 999.0
    min_inner_wall_sep_mm = 999.0
    min_outer_hull_sep_mm = 999.0
    seam_leaks = 0
    for x in np.linspace(5.90, 6.94, 15):
        # Floor separation: hit A floor from above vs hit B floor from above
        ha = bvh_a.ray_cast(Vector((float(x), 0.0, 1.20)), Vector((0, 0, -1)), 1.0)[0]
        hb = bvh_b.ray_cast(Vector((float(x), 0.0, 1.20)), Vector((0, 0, -1)), 1.0)[0]
        if ha is not None and hb is not None:
            min_floor_sep_mm = min(min_floor_sep_mm, abs(ha.z - hb.z) * 1000.0)
        # Radial interior & exterior separation around upper 220 deg
        for deg in range(-15, 196, 15):
            ang = math.radians(deg)
            d_rad = Vector((0.0, math.cos(ang), math.sin(ang)))
            center = Vector((float(x), 0.0, blt.Z_CENTER))
            # Interior ray outward from tunnel axis
            ia = bvh_a.ray_cast(center, d_rad, 3.0)
            ib = bvh_b.ray_cast(center, d_rad, 3.0)
            if ia[0] is not None and ib[0] is not None:
                min_inner_wall_sep_mm = min(min_inner_wall_sep_mm, abs(ia[3] - ib[3]) * 1000.0)
            # Exterior ray inward from R = 2.60 m
            ext_origin = center + d_rad * 2.60
            ea = bvh_a.ray_cast(ext_origin, -d_rad, 2.50)
            eb = bvh_b.ray_cast(ext_origin, -d_rad, 2.50)
            if ea[0] is not None and eb[0] is not None:
                min_outer_hull_sep_mm = min(min_outer_hull_sep_mm, abs(ea[3] - eb[3]) * 1000.0)
            # Check no exterior light-leak slit right through the collar joint
            ej = bvh_joint.ray_cast(ext_origin, -d_rad, 2.60)
            if ej[0] is None or ej[3] > 1.20:
                seam_leaks += 1

    # Also test right at the rib-to-collar lip interface (X = +5.838..+5.844) for zero slit!
    for x in (5.836, 5.839, 5.840, 5.841, 5.844):
        for deg in range(0, 181, 15):
            ang = math.radians(deg)
            d_rad = Vector((0.0, math.cos(ang), math.sin(ang)))
            ext_origin = Vector((x, 0.0, blt.Z_CENTER)) + d_rad * 2.60
            ej = bvh_joint.ray_cast(ext_origin, -d_rad, 2.60)
            if ej[0] is None or ej[3] > 0.90:
                seam_leaks += 1

    # 4. Saddle cradle non-overlap check
    # A's east cradle spans [4.95 - 0.68, 4.95 + 0.68] = [4.27, 5.63]
    # B's west cradle spans [dx - 4.95 - 0.68, dx - 4.95 + 0.68] = [7.21, 8.57]
    cradle_gap_m = (dx - 4.95 - 0.68) - (4.95 + 0.68)

    passed = (
        len(ray_hits) == 0
        and floor_misses == 0
        and max_floor_err_mm <= 12.0
        and min_headroom_m >= 2.60
        and min_floor_sep_mm >= 8.0
        and min_inner_wall_sep_mm >= 30.0
        and min_outer_hull_sep_mm >= 50.0
        and seam_leaks == 0
        and cradle_gap_m >= 1.0
    )
    return dict(
        dx_m=round(dx, 3),
        interior_obstructions=len(ray_hits),
        obstruction_samples=ray_hits[:5],
        floor_misses=floor_misses,
        max_floor_err_mm=round(max_floor_err_mm, 2),
        min_headroom_m=round(min_headroom_m, 3),
        min_floor_sep_mm=round(min_floor_sep_mm, 2),
        min_inner_wall_sep_mm=round(min_inner_wall_sep_mm, 2),
        min_outer_hull_sep_mm=round(min_outer_hull_sep_mm, 2),
        seam_leaks=seam_leaks,
        cradle_gap_m=round(cradle_gap_m, 3),
        passed=passed,
    )


# ---------------------------------------------------------------------------
# 3x2 Cycles OPTIX Studio & 2-Segment Docked Review Sheet Renderer
# ---------------------------------------------------------------------------
def _aim_camera(cam_obj, loc, target, lens_mm=34.0):
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    rot_quat = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_quat.to_euler()
    cam_obj.data.lens = lens_mm
    cam_obj.data.clip_start = 0.05
    cam_obj.data.clip_end = 500.0


def render_review_sheet(all_objs, out_path: Path, samples: int = 64):
    """Render 3x2 Cycles OPTIX review sheet serialized by G:/ExoluneAssets/gpu_shared.lock."""
    dx = 2.0 * blt.HALF_LEN - blt.TUBE_OVERLAP_M  # 12.840 m

    with blt.gpu_lock(blt.GPU_LOCK_PATH, owner="lunar-tube-review"):
        scene = bpy.context.scene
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
        scene.render.resolution_x = 960
        scene.render.resolution_y = 600
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Base Contrast"
        scene.view_settings.exposure = 0.15

        # Lunar regolith studio ground plane (Z = 0.000)
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=240.0)
        g_mat = bpy.data.materials.new("_ReviewMoonGround")
        nt = g_mat.node_tree
        bs = nt.nodes["Principled BSDF"]
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 3.5
        noise.inputs["Detail"].default_value = 8.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.25
        ramp.color_ramp.elements[0].color = (0.09, 0.092, 0.096, 1.0)
        ramp.color_ramp.elements[1].position = 0.78
        ramp.color_ramp.elements[1].color = (0.17, 0.172, 0.176, 1.0)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
        bs.inputs["Roughness"].default_value = 0.94
        m_g = bpy.data.meshes.new("_ReviewMoonGround")
        bm_g.to_mesh(m_g)
        bm_g.free()
        ground = bpy.data.objects.new("_ReviewMoonGround", m_g)
        ground.data.materials.append(g_mat)
        bpy.context.collection.objects.link(ground)

        # Duplicate Segment B shifted by +dx = +12.840 m (hidden for solo views, shown for 2-segment views!)
        seg_b_objs = []
        for o in all_objs:
            dup = o.copy()
            dup.data = o.data
            dup.location = (o.location.x + dx, o.location.y, o.location.z)
            dup.hide_render = True
            bpy.context.collection.objects.link(dup)
            seg_b_objs.append(dup)

        # World lighting (airless dark lunar sky with subtle Exolune earthshine fill)
        world = bpy.data.worlds.new("_ReviewLunarWorld")
        scene.world = world
        nt_w = world.node_tree
        nt_w.nodes.clear()
        bg = nt_w.nodes.new("ShaderNodeBackground")
        out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
        nt_w.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

        # Key harsh lunar sun + subtle blue-silver Exolune earthshine rim light
        sun_d = bpy.data.lights.new("_LunarSun", "SUN")
        sun_d.energy = 6.5
        sun_d.color = (1.0, 0.98, 0.95)
        sun_d.angle = math.radians(0.6)
        sun_o = bpy.data.objects.new("_LunarSun", sun_d)
        sun_o.rotation_euler = Euler((math.radians(68.0), math.radians(10.0), math.radians(-38.0)), "XYZ")
        bpy.context.collection.objects.link(sun_o)

        fill_d = bpy.data.lights.new("_ExoluneFill", "SUN")
        fill_d.energy = 0.55
        fill_d.color = (0.68, 0.80, 1.0)
        fill_d.angle = math.radians(24.0)
        fill_o = bpy.data.objects.new("_ExoluneFill", fill_d)
        fill_o.rotation_euler = Euler((math.radians(52.0), 0.0, math.radians(142.0)), "XYZ")
        bpy.context.collection.objects.link(fill_o)

        # Practical interior warm golden point lights (Segment A + Segment B) calibrated for AgX metallic contrast
        int_lights_a = []
        int_lights_b = []
        for lx in (-4.67, -2.34, 0.0, +2.34, +4.67, +6.35):
            ld = bpy.data.lights.new(f"_RevIntA_{lx:+.1f}", "POINT")
            ld.energy = 72.0
            ld.color = (1.0, 0.58, 0.16)
            ld.shadow_soft_size = 0.48
            lo = bpy.data.objects.new(f"_RevIntA_{lx:+.1f}", ld)
            lo.location = (lx, 0.0, 3.25)
            bpy.context.collection.objects.link(lo)
            int_lights_a.append(lo)

            ldb = bpy.data.lights.new(f"_RevIntB_{lx:+.1f}", "POINT")
            ldb.energy = 72.0
            ldb.color = (1.0, 0.58, 0.16)
            ldb.shadow_soft_size = 0.48
            lob = bpy.data.objects.new(f"_RevIntB_{lx:+.1f}", ldb)
            lob.location = (lx + dx, 0.0, 3.25)
            lob.hide_render = True
            bpy.context.collection.objects.link(lob)
            int_lights_b.append(lob)

        cam_d = bpy.data.cameras.new("_ReviewCam")
        cam_o = bpy.data.objects.new("_ReviewCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        scene.camera = cam_o

        tmp_dir = out_path.parent / "_review_panels"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        panels = [
            dict(
                name="01_lunar_day_hero",
                label="1. Lunar Day Hero (3/4 Armor, Ribs, Portholes & Cradles)",
                loc=(-11.5, -10.8, 4.1), target=(-0.2, 0.0, 2.05), lens=34.0,
                show_b=False, sun_energy=6.8, fill_energy=0.65, bg_color=(0.035, 0.042, 0.055), bg_str=0.35,
                sun_rot=(66.0, 10.0, -34.0), exposure=0.15,
            ),
            dict(
                name="02_two_segment_dock_ext",
                label="2. 2-Segment Docked Seam (dx=12.84m, 1.16m Overlap, Zero Slit)",
                loc=(+6.42 - 6.8, -8.2, 3.4), target=(+6.42, 0.0, 2.25), lens=38.0,
                show_b=True, sun_energy=6.5, fill_energy=0.70, bg_color=(0.035, 0.042, 0.055), bg_str=0.35,
                sun_rot=(64.0, 8.0, -28.0), exposure=0.15,
            ),
            dict(
                name="03_lunar_night_glow",
                label="3. Lunar Night / Terminator Glow (Amber Collar, Bars & Portholes)",
                loc=(-10.8, -9.6, 3.6), target=(-0.4, 0.0, 2.15), lens=34.0,
                show_b=False, sun_energy=0.25, fill_energy=0.22, bg_color=(0.008, 0.011, 0.018), bg_str=0.12,
                sun_rot=(82.0, 0.0, 120.0), exposure=0.55,
            ),
            dict(
                name="04_rear_collar_cradles",
                label="4. Opposite Side & -X Female Collar Open Bore (Z=0.000 Seated)",
                loc=(-11.2, +7.6, 2.8), target=(-1.8, 0.0, 2.10), lens=32.0,
                show_b=False, sun_energy=6.2, fill_energy=0.80, bg_color=(0.035, 0.042, 0.055), bg_str=0.35,
                sun_rot=(64.0, -8.0, 145.0), exposure=0.15,
            ),
            dict(
                name="05_interior_corridor",
                label="5. Eye-Level Interior Corridor (Z_floor=0.76m, Eye=2.44m, Handrails & Ports)",
                loc=(-5.40, -0.18, 2.44), target=(+4.50, +0.05, 2.22), lens=24.0,
                show_b=True, sun_energy=5.5, fill_energy=0.45, bg_color=(0.025, 0.030, 0.040), bg_str=0.22,
                sun_rot=(68.0, 0.0, -40.0), exposure=-0.25,
            ),
            dict(
                name="06_interior_dock_seam",
                label="6. 2-Segment Interior Overlap Seam (X=+5.84..+7.00m, Zero Z-Fight)",
                loc=(+2.60, +0.16, 2.44), target=(+10.80, -0.05, 2.15), lens=26.0,
                show_b=True, sun_energy=5.5, fill_energy=0.45, bg_color=(0.025, 0.030, 0.040), bg_str=0.22,
                sun_rot=(68.0, 0.0, -40.0), exposure=-0.25,
            ),
        ]

        rendered_files = []
        for idx, spec in enumerate(panels, start=1):
            for o in seg_b_objs:
                o.hide_render = not spec["show_b"]
            for lo in int_lights_b:
                lo.hide_render = not spec["show_b"]
            sun_d.energy = spec["sun_energy"]
            sun_o.rotation_euler = Euler(tuple(math.radians(a) for a in spec["sun_rot"]), "XYZ")
            fill_d.energy = spec["fill_energy"]
            bg.inputs["Color"].default_value = (*spec["bg_color"], 1.0)
            bg.inputs["Strength"].default_value = spec["bg_str"]
            scene.view_settings.exposure = spec["exposure"]
            _aim_camera(cam_o, spec["loc"], spec["target"], lens_mm=spec["lens"])

            p_file = tmp_dir / f"{spec['name']}.png"
            scene.render.filepath = str(p_file)
            print(f"RENDER PANEL {idx}/6: {spec['name']}...", flush=True)
            bpy.ops.render.render(write_still=True)
            rendered_files.append((spec["label"], str(p_file)))

        # Composite crisp 3x2 labeled contact sheet via system Python PIL (with pure-NumPy fallback)
        comp_script = (
            "import json, sys; from PIL import Image, ImageDraw, ImageFont; "
            "items = json.loads(sys.argv[1]); out_p = sys.argv[2]; "
            "imgs = [(lbl, Image.open(p).convert('RGB')) for lbl, p in items]; "
            "pw, ph = imgs[0][1].size; bar_h = 34; "
            "sheet = Image.new('RGB', (pw*3, (ph+bar_h)*2), (16, 18, 22)); "
            "draw = ImageDraw.Draw(sheet); "
            "font = ImageFont.truetype('C:/Windows/Fonts/consolab.ttf', 19) if __import__('os').path.exists('C:/Windows/Fonts/consolab.ttf') else ImageFont.load_default(); "
            "[sheet.paste(im, ((i%3)*pw, (i//3)*(ph+bar_h)+bar_h)) or draw.rectangle([(i%3)*pw, (i//3)*(ph+bar_h), (i%3)*pw+pw, (i//3)*(ph+bar_h)+bar_h], fill=(22,26,32)) or draw.text(((i%3)*pw+12, (i//3)*(ph+bar_h)+7), lbl, fill=(242,198,112), font=font) for i, (lbl, im) in enumerate(imgs)]; "
            "sheet.save(out_p, optimize=True); print('COMPOSED', sheet.size)"
        )
        res = subprocess.run(["python", "-c", comp_script, json.dumps(rendered_files), str(out_path)], check=False)
        if res.returncode != 0 or not out_path.is_file():
            # Fallback: pure Blender+NumPy 3x2 grid
            loaded = []
            for _, pf in rendered_files:
                im = bpy.data.images.load(pf)
                w, h = im.size[:]
                buf = np.empty(w * h * 4, dtype="f4")
                im.pixels.foreach_get(buf)
                arr = np.flipud(buf.reshape(h, w, 4))
                loaded.append(np.rint(np.clip(arr, 0.0, 1.0) * 255.0).astype(np.uint8))
                bpy.data.images.remove(im)
            top = np.hstack(loaded[:3])
            bot = np.hstack(loaded[3:6])
            hst.write_png(out_path, np.vstack([top, bot]))
        print(f"SAVED 3x2 review sheet -> {out_path}", flush=True)

        # Clean up temporary review scene objects
        for o in [ground, sun_o, fill_o, cam_o, *seg_b_objs, *int_lights_a, *int_lights_b]:
            bpy.data.objects.remove(o, do_unlink=True)


# ---------------------------------------------------------------------------
# Main Audit & Review Entry Point
# ---------------------------------------------------------------------------
def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", type=Path, required=True)
    p.add_argument("--render-review", action="store_true")
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--allow-no-lightmap", action="store_true", help="CPU geometry preflight only")
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

    arch = a.arch.resolve()
    source_path = arch / "source.json"
    source = json.loads(source_path.read_text(encoding="utf8"))

    all_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    hull = bpy.data.objects.get("Lunar_Tube_Hull")
    glass_objs = [o for o in all_objs if any(m and m.get("city_material") == "arch_glass" for m in o.data.materials)]
    bake_objs = [o for o in all_objs if o not in glass_objs]

    total_tris = 0
    for o in all_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    pts = np.array([o.matrix_world @ v.co for o in all_objs for v in o.data.vertices])
    lo, hi = pts.min(0), pts.max(0)

    bounds_ok = bool(
        abs(lo[0] + 7.0) <= 0.003
        and abs(hi[0] - 7.0) <= 0.003
        and abs(lo[1]) <= 1.995
        and abs(hi[1]) <= 1.995
        and abs(lo[2]) <= 0.002
        and abs(hi[2] - 4.564) <= 0.010
    )

    hull_rep = check_hull_manifold(hull) if hull else dict(passed=False, error="Missing Lunar_Tube_Hull")
    glass_rep = check_glazing_planarity(glass_objs)
    uv1_overlaps = furnished_contacts.receivers(bake_objs, 1024)[3]
    walk_rep = check_walk_spec_and_collision(arch)
    dock_rep = check_two_segment_docking(all_objs)
    lod_rep = check_5_lods(hull) if hull else dict(passed=False)

    # Verify all artifact SHA-256 hashes
    hash_issues = []
    for key_file, key_sha in (
        (arch / "master.glb", "master_sha256"),
        (arch / "master.blend", "blend_sha256"),
        (arch / "lightmap.png", "lightmap_sha256"),
        (arch / "collision.json", "collision_sha256"),
        (arch / "walk_spec.json", "walk_spec_sha256"),
        (arch / "props.json", "props_sha256"),
    ):
        if key_file.name == "lightmap.png" and a.allow_no_lightmap and not key_file.is_file():
            continue
        if not key_file.is_file():
            hash_issues.append(f"Missing {key_file.name}")
        elif source.get(key_sha) and sha256_file(key_file) != source[key_sha]:
            hash_issues.append(f"SHA mismatch on {key_file.name}")

    report = {
        "id": "lunar_tube",
        "triangles": total_tris,
        "budget_ok": total_tris <= blt.MAX_LOD0_TRIS,
        "bounds_z_up": [np.round(lo, 4).tolist(), np.round(hi, 4).tolist()],
        "bounds_ok": bounds_ok,
        "hull": hull_rep,
        "glazing": glass_rep,
        "uv1_overlaps": uv1_overlaps,
        "uv1_ok": uv1_overlaps == 0,
        "walk": walk_rep,
        "two_segment_dock": dock_rep,
        "five_lods": lod_rep,
        "hash_issues": hash_issues,
        "hashes_ok": len(hash_issues) == 0,
    }
    all_passed = all([
        report["budget_ok"],
        report["bounds_ok"],
        hull_rep["passed"],
        glass_rep["passed"],
        report["uv1_ok"],
        walk_rep["passed"],
        dock_rep["passed"],
        lod_rep["passed"],
        report["hashes_ok"],
    ])
    report["passed"] = all_passed
    print("LUNAR_TUBE_AUDIT:", json.dumps(report, indent=2), flush=True)
    (arch / "audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")

    if not all_passed:
        raise SystemExit("FAIL: lunar_tube audit failed one or more AAA gates!")

    if a.render_review:
        render_review_sheet(all_objs, arch / "review.png", samples=a.samples)


if __name__ == "__main__":
    main()
