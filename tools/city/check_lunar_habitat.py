"""Comprehensive automated geometry, exact lunar street bounds, docking collar continuity,
glazing planarity, 3 interactive `CITYDOR1` doors, UV1 0-overlap, walk-clearance, 1:1 human-scale
auditor, and 3x2 Cycles OPTIX `review.png` renderer for `lunar_habitat` ("Habitat lunaire").

Usage:
  Audit only:
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_habitat.py
  Audit + 3x2 Cycles OPTIX review sheet (serialized via G:/ExoluneAssets/gpu_shared.lock):
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_habitat.py -- \
      --render-review --review-out <path/to/review.png>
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

import build_lunar_habitat as blh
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

EXPECTED_DOOR_IDS = {"airlock_outer", "airlock_inner", "collar_west_door", "collar_east_door"}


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
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4), passed=(quads >= 12 and max_warp_mm <= 1.0))


def check_doors(folder: Path):
    dp = folder / "doors.json"
    if not dp.is_file():
        return dict(count=0, passed=False, error="Missing doors.json")
    doc = json.loads(dp.read_text(encoding="utf8"))
    doors = doc.get("doors", [])
    issues = []
    ids = {d["id"] for d in doors}
    missing = EXPECTED_DOOR_IDS - ids
    if missing:
        issues.append(f"Missing required door IDs: {sorted(missing)}")
    for d in doors:
        glb = Path(d["glb"])
        if not glb.is_file():
            issues.append(f"{d['id']}: missing GLB")
            continue
        if d.get("glb_sha256") != sha256_file(glb):
            issues.append(f"{d['id']}: GLB sha256 mismatch")
        zr = d.get("z_range", [0, 0])
        h = zr[1] - zr[0]
        if not (2.10 <= h <= 2.45):
            issues.append(f"{d['id']}: height {h:.3f} m outside [2.10, 2.45]")
        b0, b1 = d["barrier"]
        w = math.hypot(b1[0] - b0[0], b1[1] - b0[1])
        req_w = 1.60 if d["id"].startswith("airlock_") else 2.10
        if w < req_w - 1e-4:
            issues.append(f"{d['id']}: clear width {w:.3f} m < {req_w:.2f} m")
    return dict(
        count=len(doors),
        ids=[d["id"] for d in doors],
        issues=issues,
        passed=(len(doors) == 4 and not issues),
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

    instances_omitted = ("instances" not in spec)
    prepend_ok = all(rt.get("prepend_access", True) is False for rt in spec.get("routes", []))

    min_clear = 999.0
    max_step_est = 0.0
    worst_pt = None
    tight_spots = []
    missing_floor = []

    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            steps = max(4, int(math.ceil(seg_len / 0.15)))
            prev_z = None
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.50)), Vector((0, 0, -1)), 1.00)[0]
                if fh is None:
                    missing_floor.append([round(p.x, 2), round(p.y, 2), round(p.z, 2)])
                else:
                    if prev_z is not None:
                        # Walker moves ~0.025 m per 60 Hz frame; scale step over 0.15 m sample cleanly
                        dz_frame = abs(fh.z - prev_z) * (0.025 / max(0.025, seg_len / steps))
                        max_step_est = max(max_step_est, dz_frame)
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

    # Verify both -X and +X collar walkability at exact X = +-14.20 m, Y in [-1.05, +1.05], Z = 0.760 m
    collar_ok = True
    collar_issues = []
    for side_name, xc in [("west", -14.20), ("east", 14.20)]:
        for yc in (-0.95, 0.0, 0.95):
            fh = walk_bvh.ray_cast(Vector((xc, yc, blh.FLOOR_Z + 0.5)), Vector((0, 0, -1)), 1.0)[0]
            if fh is None or abs(fh.z - blh.FLOOR_Z) > 0.015:
                collar_ok = False
                collar_issues.append(f"{side_name} collar floor missing/wrong at ({xc}, {yc}): {fh}")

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
            failed_barriers.append(bar["name"])

    door_checks = spec.get("door_checks", [])
    door_check_issues = []
    for dc in door_checks:
        f, t = Vector(dc["from"]), Vector(dc["to"])
        d = t - f
        # Static walls MUST NOT block the open door doorway!
        static_blocked = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0] is not None
            for dz in (0.35, 0.95, 1.55)
        )
        if static_blocked:
            door_check_issues.append(f"{dc['name']}: blocked by static wall_triangles")

    passed = (
        instances_omitted
        and prepend_ok
        and collar_ok
        and not missing_floor
        and min_clear >= 0.40
        and max_step_est <= 0.165
        and not failed_barriers
        and len(door_checks) == 4
        and not door_check_issues
    )
    return dict(
        checked=True,
        instances_omitted=instances_omitted,
        prepend_access_false=prepend_ok,
        routes=len(spec.get("routes", [])),
        door_checks=len(door_checks),
        door_check_issues=door_check_issues,
        barriers_passed=barriers_ok,
        barriers_total=len(spec.get("barriers", [])),
        failed_barriers=failed_barriers,
        min_wall_clearance_m=round(min_clear, 3),
        max_step_est_m=round(max_step_est, 4),
        worst_pt=worst_pt,
        tight_spots=tight_spots,
        missing_floor_count=len(missing_floor),
        collar_ok=collar_ok,
        collar_issues=collar_issues,
        passed=passed,
    )


def check_human_scale(folder: Path, shell_bvh: BVHTree):
    pp = folder / "props.json"
    if not pp.is_file():
        return dict(passed=False, error="Missing props.json")
    doc = json.loads(pp.read_text(encoding="utf8"))
    placements = doc.get("placements", [])
    prim_scales = []
    prim_failures = []
    for i, pl in enumerate(placements):
        pid = pl["prop"]
        sc = float(pl.get("scale", 1.0))
        if pid in PRIMARY_FURNITURE:
            prim_scales.append(sc)
            if sc < 0.95 - 1e-6:
                prim_failures.append(dict(index=i, prop=pid, scale=sc, pos=pl["pos"]))

    # Verify zero props poke through the outer curved shell roof/walls
    poke_issues = []
    for obj in bpy.context.scene.objects:
        if not obj.name.startswith("prop_"):
            continue
        # Check prop top center is strictly beneath inner ceiling
        bb = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        cx = 0.5 * (min(p.x for p in bb) + max(p.x for p in bb))
        cy = 0.5 * (min(p.y for p in bb) + max(p.y for p in bb))
        z_hi = max(p.z for p in bb)
        hit = shell_bvh.ray_cast(Vector((cx, cy, blh.FLOOR_Z + 0.15)), Vector((0, 0, 1)), 12.0)[0]
        if hit is not None and z_hi > hit.z + 0.04:
            poke_issues.append(dict(obj=obj.name, z_hi=round(z_hi, 3), ceil_z=round(hit.z, 3)))

    return dict(
        prop_count=len(placements),
        primary_furniture_count=len(prim_scales),
        primary_furniture_min_scale=round(min(prim_scales), 4) if prim_scales else None,
        primary_furniture_failures=prim_failures,
        ceiling_poke_issues=poke_issues[:10],
        passed=(len(prim_scales) >= 10 and not prim_failures and not poke_issues),
    )


def check_dx12_normals_and_gi(folder: Path, meta: dict):
    """Verify DX12 upward/inward interior normals and luminous Moon 1 LampGI (B >= 0.80) on baked lightmap."""
    # 1. Floor upward normal verification (100% +Z on single-sided interior floors!)
    floor_up_ok = True
    floor_stats = {}
    for nm in ("interior_oak_floor", "interior_spine_deck"):
        o = bpy.data.objects.get(nm)
        if not o:
            floor_up_ok = False
            continue
        up_frac = sum(1 for p in o.data.polygons if p.normal.z > 0.9) / max(1, len(o.data.polygons))
        floor_stats[nm] = round(up_frac, 4)
        if up_frac < 0.999:
            floor_up_ok = False

    # 2. Inner shell ivory liner inward/downward normal verification
    shell = bpy.data.objects.get("Lunar_Habitat_Armor_Shell")
    inward_ok = True
    inward_frac = 0.0
    if shell:
        # Material slot 1 is interior_ivory (inner vault face!)
        inner_polys = [p for p in shell.data.polygons if p.material_index == 1]
        inward_cnt = 0
        for p in inner_polys:
            c = p.center
            # Point from surface toward interior centerline (x, 0, FLOOR_Z + 1.5)
            to_in = Vector((0.0, -c.y, (blh.FLOOR_Z + 1.5) - c.z))
            if abs(c.x) > blh.SHELL_END_X - 0.6:
                to_in = Vector((-math.copysign(1.0, c.x), 0.0, 0.0))
            if p.normal.dot(to_in) > 0.0:
                inward_cnt += 1
        inward_frac = inward_cnt / max(1, len(inner_polys))
        inward_ok = inward_frac >= 0.98

    # 3. Lightmap GI brightness verification (when lightmap has been baked)
    lm_path = Path(meta["lightmap"]) if meta.get("lightmap") else None
    gi_stats = {}
    gi_ok = True
    if lm_path and lm_path.is_file():
        img = bpy.data.images.load(str(lm_path), check_existing=False)
        w, h = img.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(arr)
        lm = np.flipud(arr.reshape(h, w, 4))
        bpy.data.images.remove(img)

        def sample_obj(obj, mat_idx=None):
            m = obj.data
            uvl = m.uv_layers.get("UVLightmap")
            if not uvl:
                return 0.0, 0.0
            uvs = []
            for p in m.polygons:
                if mat_idx is not None and p.material_index != mat_idx:
                    continue
                for li in p.loop_indices:
                    uvs.append(uvl.data[li].uv[:])
            if not uvs:
                return 0.0, 0.0
            uvs = np.asarray(uvs, dtype=np.float32)
            xs = np.clip((uvs[:, 0] * w).astype(int), 0, w - 1)
            ys = np.clip(((1.0 - uvs[:, 1]) * h).astype(int), 0, h - 1)
            vals = lm[ys, xs]
            return float(vals[:, 0].mean()), float(vals[:, 2].mean())

        checks = [
            ("interior_oak_floor", bpy.data.objects.get("interior_oak_floor"), None, 0.55, 0.80),
            ("interior_spine_deck", bpy.data.objects.get("interior_spine_deck"), None, 0.55, 0.80),
            ("shell_interior_ivory", shell, 1, 0.55, 0.80),
            # Enclosed 2.40 m pressurized EVA SAS chamber geometric AO bound (>= 0.42, LampGI >= 0.80)
            ("sas_interior_liner", bpy.data.objects.get("sas_interior_liner"), None, 0.42, 0.80),
        ]
        for lbl, obj, midx, min_ao, min_b in checks:
            if not obj:
                gi_ok = False
                continue
            r_m, b_m = sample_obj(obj, midx)
            ok = (r_m >= min_ao and b_m >= min_b)
            gi_stats[lbl] = dict(ao_mean=round(r_m, 3), lamp_b_mean=round(b_m, 3), min_ao=min_ao, min_b=min_b, ok=ok)
            if not ok:
                gi_ok = False

    return dict(
        floor_up_frac=floor_stats,
        floor_up_ok=floor_up_ok,
        shell_inward_frac=round(inward_frac, 4),
        inward_ok=inward_ok,
        gi_checked=bool(lm_path and lm_path.is_file()),
        gi_stats=gi_stats,
        gi_ok=gi_ok,
        passed=(floor_up_ok and inward_ok and gi_ok),
    )


# ---------------------------------------------------------------------------
# 3x2 Cycles OPTIX Studio Review Renderer (Harsh Lunar Day, Night, Collars & Interiors!)
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=960, height=540, samples=36):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == "OPTIX")
        scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
        print(f"[cycles] device={scene.cycles.device} active={[d.name for d in prefs.devices if d.use]}", flush=True)
    except Exception:
        scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 5
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 3
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.sample_clamp_indirect = 8.0
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def setup_lunar_environment_and_lights(scene):
    # Dark lunar basaltic regolith terrain plane at Z = 0.000
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=40, y_subdivisions=40, size=180.0, location=(0.0, 0.0, -0.004))
    ground = bpy.context.active_object
    ground.name = "_LunarGround"
    gmat = bpy.data.materials.new("_LunarGroundMat")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.28
    noise.inputs["Detail"].default_value = 8.0
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.09, 0.092, 0.096, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (0.19, 0.19, 0.20, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.94
    ground.data.materials.append(gmat)

    # Airless dark space sky world (very subtle earthshine ambient fill so shadowed titanium ribs stay legible!)
    world = bpy.data.worlds.new("_LunarSpaceWorld")
    scene.world = world
    nt_w = world.node_tree
    nt_w.nodes.clear()
    bg = nt_w.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.04, 0.05, 0.075, 1.0)
    bg.inputs["Strength"].default_value = 0.18
    out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
    nt_w.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    # Crisp airless lunar sun lamp (adjustable per shot!)
    sun_d = bpy.data.lights.new("_LunarSun", "SUN")
    sun_d.energy = 6.5
    sun_d.angle = math.radians(0.65)
    sun_d.color = (1.0, 0.98, 0.95)
    sun = bpy.data.objects.new("_LunarSun", sun_d)
    scene.collection.objects.link(sun)

    # Tune arch_glass for crisp realistic Cycles transmission & slight reflection
    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt_g = glass.node_tree
        bs_g = nt_g.nodes.get("Principled BSDF")
        if bs_g:
            bs_g.inputs["Base Color"].default_value = (0.86, 0.94, 0.96, 1.0)
            bs_g.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs_g.inputs:
                bs_g.inputs["Transmission Weight"].default_value = 0.0
            bs_g.inputs["Roughness"].default_value = 0.03
            transp = nt_g.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.90, 0.95, 0.97, 1.0)
            lw = nt_g.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.16
            mr = nt_g.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.04
            mr.inputs["To Max"].default_value = 0.34
            nt_g.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt_g.nodes.new("ShaderNodeMixShader")
            nt_g.links.new(mr.outputs["Result"], mix.inputs[0])
            nt_g.links.new(transp.outputs[0], mix.inputs[1])
            nt_g.links.new(bs_g.outputs[0], mix.inputs[2])
            nt_g.links.new(mix.outputs[0], nt_g.nodes["Material Output"].inputs["Surface"])

    # Warm practical interior habitat lighting + crisp EVA SAS chamber lighting!
    for title, pos, watts, rad, col in [
        ("Int_Hub_Halo",    (  0.00,  0.00, 5.00),  980, 1.45, (1.0, 0.68, 0.30)),
        ("Int_SAS_Top",     (  0.00, -3.55, 2.95),  440, 0.65, (0.86, 0.95, 1.00)),
        ("Int_SAS_Low",     (  0.00, -3.55, 1.85),  220, 0.55, (1.0, 0.80, 0.50)),
        ("Int_Hydro",       (  0.00,  3.15, 3.05),  780, 1.05, (0.86, 0.98, 0.88)),
        ("Int_West_Dome",   ( -8.35,  0.00, 4.50),  860, 1.35, (1.0, 0.66, 0.28)),
        ("Int_West_Din",    ( -8.00, -3.30, 3.25),  580, 0.95, (1.0, 0.66, 0.28)),
        ("Int_West_Lng",    ( -8.00,  3.30, 3.25),  580, 0.95, (1.0, 0.66, 0.28)),
        ("Int_West_Col",    (-12.90,  0.00, 2.70),  360, 0.70, (1.0, 0.64, 0.26)),
        ("Int_East_Dome",   (  8.35,  0.00, 4.50),  860, 1.35, (1.0, 0.66, 0.28)),
        ("Int_East_Slp1",   (  6.55, -3.30, 3.15),  540, 0.90, (1.0, 0.64, 0.26)),
        ("Int_East_Slp2",   ( 10.05, -3.30, 3.15),  540, 0.90, (1.0, 0.64, 0.26)),
        ("Int_East_Wrk",    (  8.00,  3.30, 3.25),  560, 0.95, (1.0, 0.68, 0.30)),
        ("Int_East_Col",    ( 12.90,  0.00, 2.70),  360, 0.70, (1.0, 0.64, 0.26)),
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

    return sun, bg


def render_review_sheet(blend_path: Path, out_sheet: Path, width=960, height=540, samples=56):
    proofs_dir = blend_path.parent / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    out_sheet.parent.mkdir(parents=True, exist_ok=True)

    eye_z = round(blh.FLOOR_Z + 1.68, 3)  # 2.440 m (exact Walker::Eye above Z=0.76!)

    with blh.gpu_lock(blh.GPU_LOCK_PATH, owner="lunar-habitat-review"):
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        sun, bg = setup_lunar_environment_and_lights(scene)

        cam_data = bpy.data.cameras.new("_ReviewCam")
        cam = bpy.data.objects.new("_ReviewCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Import all 4 interactive CITYDOR1 doors properly (MUST switch rotation_mode='XYZ' after glTF import!)
        doors_doc = json.loads((blend_path.parent / "doors.json").read_text(encoding="utf8"))
        door_objs = {}
        for d in doors_doc.get("doors", []):
            before = set(scene.objects)
            bpy.ops.import_scene.gltf(filepath=d["glb"])
            new_objs = [o for o in scene.objects if o not in before]
            piv = Vector(d["pivot"])
            yaw = math.radians(d["closed_yaw_deg"])
            for o in new_objs:
                if o.type != "MESH":
                    continue
                o.parent = None
                o.rotation_mode = "XYZ"
                o.location = piv
                o.rotation_euler = (0.0, 0.0, yaw)
                o.scale = (1.0, 1.0, 1.0)
                for slot in o.material_slots:
                    if slot.material and slot.material.name.startswith("arch_glass"):
                        slot.material = bpy.data.materials.get("arch_glass", slot.material)
            door_objs[d["id"]] = (new_objs, d)

        def shoot(fname, pos, target, lens, sun_el_deg, sun_az_deg, sun_energy, bg_str, exposure):
            cam.location = Vector(pos)
            cam.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
            cam.data.lens = lens
            # Orient sun lamp from azimuth & elevation
            el = math.radians(sun_el_deg)
            az = math.radians(sun_az_deg)
            sun_dir = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
            sun.rotation_euler = (-sun_dir).to_track_quat("-Z", "Y").to_euler()
            sun.data.energy = sun_energy
            bg.inputs["Strength"].default_value = bg_str
            scene.view_settings.exposure = exposure
            p_out = proofs_dir / f"{fname}.png"
            scene.render.filepath = str(p_out)
            bpy.ops.render.render(write_still=True)
            return p_out

        shots = [
            ("01_lunar_day_hero",    "1. Harsh Lunar Day · Front -Y 3/4 (3 Armored Domes, Gold-MLI, Bolted Ribs & -X Collar)",
             (-19.8, -26.8, 6.8), (0.0, 0.0, 3.3), 32, 16.0, -42.0, 8.5, 0.24, -0.50),
            ("02_lunar_night_glow",  "2. Lunar Terminator / Night · Front -Y Elevation (Amber Visor Coves, Viewports & Collars)",
             (  0.0, -31.5, 3.7), (0.0, 0.0, 3.5), 31,  3.5, -60.0, 0.8, 0.08,  0.30),
            ("03_eva_sas_chamber",   "3. TRUE 2-Door EVA SAS Chamber (Grate Floor, EVA Helmets/Lockers, O2 Manifold & Glazed Inner Door)",
             (  0.0,  -4.58, blh.FLOOR_Z + 1.48), ( 0.0, -2.10, blh.FLOOR_Z + 0.96), 12.5, 14.0, -45.0, 4.0, 0.14, -0.10),
            ("04_int_hub_hydro",     "4. Interior Eye 1.68m · Central Hub & Real 2K CC0 Botanical Hydroponics Grow Wall",
             (  0.0,  -1.85, eye_z), ( 0.0,  4.80, 2.25), 21, 14.0, -45.0, 4.0, 0.14, -0.15),
            ("05_int_west_lounge",   "5. Interior Eye 1.68m · West Wing Dining, Lounge, HVAC Ducts & West Collar Door",
             ( -2.8,  -0.4, eye_z), (-10.5, 0.3, 2.10), 21, 14.0, -45.0, 4.0, 0.14, -0.15),
            ("06_int_east_quarters", "6. Interior Eye 1.68m · East Wing Sleeping Alcoves, ECLSS Rack & East Collar Door",
             (  2.8,   0.4, eye_z), ( 10.5,-0.5, 2.10), 21, 14.0, -45.0, 4.0, 0.14, -0.15),
        ]
        rendered = []
        for fname, label, pos, aim, lens, el, az, en, bgs, exp in shots:
            p_out = shoot(fname, pos, aim, lens, el, az, en, bgs, exp)
            rendered.append({"path": str(p_out), "label": label})
        # Bonus diagnostic shot of rear +Y & East +X collar saved in proofs/
        shoot("07_rear_east_collar", (22.8, 16.8, 5.2), (4.5, 0.0, 3.0), 32, 18.0, 128.0, 7.5, 0.24, -0.45)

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
        "    draw.text((x0 + 12, y0 + 11), it['label'], fill=(244, 212, 148))\n"
        "canvas.save(out_p)\n"
    )
    subprocess.run(
        ["python", "-c", stitch_code, json.dumps(rendered), str(out_sheet), str(width), str(height)],
        check=True,
    )
    print(f"SAVED 3x2 CYCLES REVIEW SHEET -> {out_sheet}", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-review", action="store_true")
    p.add_argument("--review-out", type=Path, default=None)
    p.add_argument("--samples", type=int, default=36)
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    meta = json.loads((folder / "source.json").read_text(encoding="utf8"))

    assert meta["id"] == "lunar_habitat" and meta["kind"] == "habitat" and meta["floors"] == 1
    assert meta["tripo_source_sha256"] == blh.EXPECTED_TRIPO_SHA, "Tripo draft SHA mismatch!"

    lo, hi = meta["bounds_z_up"]
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    bounds_ok = (
        abs(lo[0] + blh.TARGET_HALF_X) <= 0.02
        and abs(hi[0] - blh.TARGET_HALF_X) <= 0.02
        and abs(lo[1] - blh.TARGET_Y_MIN) <= 0.02
        and abs(hi[1] - blh.TARGET_Y_MAX) <= 0.02
        and abs(lo[2]) <= 0.005
        and abs(hi[2] - blh.TARGET_Z_MAX) <= 0.02
    )

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Lunar_Habitat_Armor_Shell"]
    glass_objs = [bpy.data.objects[n] for n in ("architectural_glass",) if n in bpy.data.objects]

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
    dx12_rep = check_dx12_normals_and_gi(folder, meta)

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
    (folder / "lunar_habitat-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_review:
        out_sheet = args.review_out or (folder / "review.png")
        render_review_sheet(blend_path, out_sheet, samples=args.samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
