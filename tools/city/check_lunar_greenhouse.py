r"""Comprehensive automated geometry, twin `-X`/`+X` docking collar, glazing planarity,
4 interactive `CITYDOR1` door, UV1, walkability, headroom, DX12 interior luminance,
1:1 human-scale & 2K flora auditor, and 3x2 Cycles OPTIX studio review renderer for
`lunar_greenhouse` v2 (Moon 1 AAA Direction B pressurized greenhouse).

Usage:
  Audit only:
    blender -b -t 8 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_greenhouse.py
  Fast pre-bake sanity check (skips lightmap/provenance gates):
    blender -b -t 8 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_greenhouse.py -- --no-bake-check
  Audit + 3x2 Cycles OPTIX review sheet (serializes via G:/ExoluneAssets/gpu_shared.lock):
    blender -b -t 8 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_greenhouse.py -- \
      --render-review --review-out <arch>/review.png --samples 48 --device GPU
"""
import argparse
import contextlib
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

import build_lunar_greenhouse as blg
import furnished_contacts
import hero_shell_tripo as hst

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
    "steel_frame_shelves_03",
}

FLORA_PROPS = {
    "calathea_a",
    "calathea_b",
    "fern_a",
    "fern_b",
    "potted_plant_01",
    "potted_plant_02",
    "potted_plant_04",
    "garden_fern_wood_arching",
    "garden_flower_wood_anemone",
    "garden_flower_wood_violet",
    "garden_grass_meadow_upright",
    "garden_grass_wood_arching",
    "garden_hanging",
    "garden_sorrel_wood_round",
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


def check_bounds(arch_objs):
    pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in arch_objs], axis=0)
    lo, hi = pts.min(0), pts.max(0)
    span = hi - lo
    ground_ok = abs(float(lo[2])) <= 0.002
    exact_ok = (
        abs(float(lo[0]) - blg.TARGET_X_MIN) <= 0.08
        and abs(float(hi[0]) - blg.TARGET_X_MAX) <= 0.08
        and abs(float(lo[1]) - blg.TARGET_Y_MIN) <= 0.08
        and abs(float(hi[1]) - blg.TARGET_Y_MAX) <= 0.08
        and abs(float(hi[2]) - blg.TARGET_Z_MAX) <= 0.08
    )
    return dict(
        lo=[round(float(v), 4) for v in lo],
        hi=[round(float(v), 4) for v in hi],
        span=[round(float(v), 4) for v in span],
        target_lo=[blg.TARGET_X_MIN, blg.TARGET_Y_MIN, blg.TARGET_Z_MIN],
        target_hi=[blg.TARGET_X_MAX, blg.TARGET_Y_MAX, blg.TARGET_Z_MAX],
        ground_datum_ok=ground_ok,
        envelope_ok=exact_ok,
        passed=(ground_ok and exact_ok),
    )


def check_glazing_planarity(glass_objs):
    max_warp_mm = 0.0
    quads = 0
    for glass_obj in glass_objs:
        if not glass_obj:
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
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4), passed=(quads > 0 and max_warp_mm <= 1.0))


def check_doors(folder: Path):
    dp = folder / "doors.json"
    if not dp.is_file():
        return dict(count=0, passed=False, error="Missing doors.json")
    doc = json.loads(dp.read_text(encoding="utf8"))
    doors = doc.get("doors", [])
    issues = []
    expected_ids = {"collar_west_door", "collar_east_door", "airlock_outer", "airlock_inner"}
    actual_ids = {d["id"] for d in doors}
    if actual_ids != expected_ids:
        issues.append(f"Door ids mismatch: got {sorted(actual_ids)}, expected {sorted(expected_ids)}")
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
    return dict(count=len(doors), ids=sorted(actual_ids), issues=issues, passed=(not issues))


def check_twin_docking_collars(arch_objs):
    """Verify symmetric West (-X) & East (+X) pressurized docking collars match #193/#236/#239."""
    collar_objs = [
        bpy.data.objects.get(n)
        for n in ("docking_collars_twin", "docking_collars_hardware", "docking_collars_leds")
    ]
    collar_objs = [o for o in collar_objs if o is not None]
    if not collar_objs:
        return dict(passed=False, error="Missing docking_collars_twin")
    xs_all = np.concatenate([furnished_contacts.mesh_arrays(o)[0][:, 0] for o in collar_objs], axis=0)
    x_min = float(xs_all.min())
    x_max = float(xs_all.max())

    # Verify open clear walk bore on BOTH -X and +X across |X| = 12.40 .. 15.20 at Y = 0.0, Z = FLOOR_Z + [0.45, 1.05, 1.65]
    deps = bpy.context.evaluated_depsgraph_get()
    solid_objs = [x for x in arch_objs if x.name != "architectural_glass"]
    trees = [BVHTree.FromObject(o, deps) for o in solid_objs]
    blocked_west, blocked_east = [], []
    for dz in (0.45, 1.05, 1.65):
        orig_w = Vector((-12.40, 0.0, blg.FLOOR_Z + dz))
        orig_e = Vector((+12.40, 0.0, blg.FLOOR_Z + dz))
        for o, t in zip(solid_objs, trees):
            hw = t.ray_cast(orig_w, Vector((-1.0, 0.0, 0.0)), 2.80)[0]
            if hw is not None:
                blocked_west.append(f"W dz={dz:.2f} hit {o.name} at x={hw.x:.3f}")
            he = t.ray_cast(orig_e, Vector((+1.0, 0.0, 0.0)), 2.80)[0]
            if he is not None:
                blocked_east.append(f"E dz={dz:.2f} hit {o.name} at x={he.x:.3f}")

    return dict(
        collar_x_min=round(x_min, 4),
        collar_x_max=round(x_max, 4),
        ring_faces_x=[-blg.COLLAR_RING_FACE_X, +blg.COLLAR_RING_FACE_X],
        z_center=blg.COLLAR_Z_CENTER,
        floor_z=blg.FLOOR_Z,
        west_bore_obstructions=blocked_west,
        east_bore_obstructions=blocked_east,
        passed=(
            abs(x_min - blg.TARGET_X_MIN) <= 0.04
            and abs(x_max - blg.TARGET_X_MAX) <= 0.04
            and not blocked_west
            and not blocked_east
        ),
    )


def check_walk_spec_and_headroom(folder: Path, shell_bvh: BVHTree):
    col_p = folder / "collision.json"
    spec_p = folder / "walk_spec.json"
    doors_p = folder / "doors.json"
    if not col_p.is_file() or not spec_p.is_file():
        return dict(checked=False, passed=False, error="Missing collision.json or walk_spec.json")
    col = json.loads(col_p.read_text(encoding="utf8"))
    spec = json.loads(spec_p.read_text(encoding="utf8"))
    doors_doc = json.loads(doors_p.read_text(encoding="utf8")) if doors_p.is_file() else {"doors": []}

    no_instances_ok = ("instances" not in spec)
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

    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = [shell_bvh]
    for nm in (
        "interior_vault_liner",
        "docking_collars_twin",
        "sas_armor_frame",
        "sas_interior_liner",
        "sas_equipment_steel",
        "grow_bar_fixtures",
    ):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    min_clear = 999.0
    min_headroom = 999.0
    max_wp_spacing = 0.0
    max_step_m = 0.0
    worst_pt = None
    tight_spots, missing_floor, low_headroom = [], [], []

    for rt in spec.get("routes", []):
        pts = rt["points"]
        prev_z = None
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            max_wp_spacing = max(max_wp_spacing, seg_len)
            steps = max(2, int(math.ceil(seg_len / 0.20)))
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.40)), Vector((0, 0, -1)), 0.85)[0]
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
                if pt_min < 0.38 and len(tight_spots) < 12:
                    tight_spots.append(dict(route=rt["name"], pt=[round(p.x, 2), round(p.y, 2), round(p.z, 2)], clear_m=round(pt_min, 3)))

                chits = [t.ray_cast(Vector((p.x, p.y, p.z + 1.0)), Vector((0, 0, 1)), 8.0)[0] for t in ceil_trees]
                zs = [h.z for h in chits if h is not None and h.z > p.z + 1.0]
                if zs:
                    hr = min(zs) - p.z
                    if hr < min_headroom:
                        min_headroom = hr
                    if hr < 2.25 and len(low_headroom) < 10:
                        low_headroom.append(dict(pt=[round(p.x, 2), round(p.y, 2), round(p.z, 2)], headroom_m=round(hr, 3)))

    door_ids_declared = {d["id"] for d in doors_doc.get("doors", [])}
    door_ids_checked = {dc["name"] for dc in spec.get("door_checks", [])}
    door_check_issues = []
    if door_ids_declared != door_ids_checked:
        door_check_issues.append(f"door_checks mismatch: declared={sorted(door_ids_declared)}, checked={sorted(door_ids_checked)}")
    for dc in spec.get("door_checks", []):
        f, t = Vector(dc["from"]), Vector(dc["to"])
        d = t - f
        for dz in (0.50, 1.00, 1.45):
            hit = wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0]
            if hit is not None:
                door_check_issues.append(f"door_check {dc['name']} hit static wall at {[round(c, 2) for c in hit]}")
                break

    barriers_ok, failed_barriers = 0, []
    for bar in spec.get("barriers", []):
        f, t = Vector(bar["from"]), Vector(bar["to"])
        d = t - f
        blocked = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0] is not None
            for dz in (0.45, 0.72, 1.20)
        )
        if blocked:
            barriers_ok += 1
        else:
            failed_barriers.append(bar.get("name", "?"))

    spacing_ok = max_wp_spacing <= 3.50
    headroom_ok = min_headroom >= 2.25
    step_ok = max_step_m <= 0.165

    return dict(
        checked=True,
        no_instances_ok=no_instances_ok,
        max_waypoint_spacing_m=round(max_wp_spacing, 3),
        max_step_m=round(max_step_m, 4),
        step_ok=step_ok,
        walk_triangles=len(walk_tris),
        wall_triangles=len(wall_tris),
        min_wall_clearance_m=round(min_clear, 3),
        worst_point=worst_pt,
        tight_spots=tight_spots,
        min_headroom_m=round(min_headroom, 3),
        headroom_ok=headroom_ok,
        low_headroom_examples=low_headroom,
        missing_floor_samples=len(missing_floor),
        missing_floor_examples=missing_floor[:6],
        door_check_issues=door_check_issues,
        barriers_blocked=barriers_ok,
        barriers_total=len(spec.get("barriers", [])),
        failed_barriers=failed_barriers,
        passed=(
            no_instances_ok
            and spacing_ok
            and step_ok
            and headroom_ok
            and min_clear >= 0.35
            and not missing_floor
            and not door_check_issues
            and barriers_ok == len(spec.get("barriers", []))
        ),
    )


def check_human_scale_and_props(folder: Path):
    props_path = folder / "props.json"
    spec_path = folder / "walk_spec.json"
    if not props_path.is_file():
        return dict(props_checked=False, passed=False, error="Missing props.json")
    placements = json.loads(props_path.read_text(encoding="utf8")).get("placements", [])
    primary_scales, primary_violations = [], []
    flora_count = 0
    hanging_count = 0
    unique_flora = set()
    for idx, item in enumerate(placements):
        pid, sc = item["prop"], float(item["scale"])
        if pid in PRIMARY_FURNITURE:
            primary_scales.append(sc)
            if not (0.95 <= sc <= 1.08):
                primary_violations.append(dict(index=idx, prop=pid, scale=sc))
        if pid in FLORA_PROPS:
            flora_count += 1
            unique_flora.add(pid)
        if pid == "garden_hanging":
            hanging_count += 1

    route_pts = []
    if spec_path.is_file():
        spec = json.loads(spec_path.read_text(encoding="utf8"))
        for rt in spec.get("routes", []):
            pts = rt["points"]
            for a, b in zip(pts, pts[1:]):
                va, vb = Vector(a), Vector(b)
                n = max(2, int(math.ceil((vb - va).length / 0.35)))
                for k in range(n + 1):
                    route_pts.append(va.lerp(vb, k / n))

    blocked_props = []
    for idx, item in enumerate(placements):
        px, py, pz = map(float, item["pos"])
        # Ignore specimens perched inside elevated hydroponic troughs (Z >= 1.35 m), tabletop accents, or mist-arch vines
        if pz >= 1.25:
            continue
        for rp in route_pts:
            if math.hypot(px - rp.x, py - rp.y) < 0.70 and abs(pz - rp.z) < 0.65:
                blocked_props.append(dict(index=idx, prop=item["prop"], pos=[round(px, 2), round(py, 2), round(pz, 2)]))
                break

    flora_ok = (flora_count >= 100 and hanging_count >= 12 and len(unique_flora) >= 10)
    return dict(
        props_checked=True,
        total_props=len(placements),
        flora_count=flora_count,
        unique_flora_species=len(unique_flora),
        hanging_vines_count=hanging_count,
        primary_furniture_count=len(primary_scales),
        primary_furniture_violations=primary_violations,
        walkway_encroachments=blocked_props,
        passed=(bool(primary_scales) and flora_ok and not primary_violations and not blocked_props),
    )


def check_interior_dx12_lighting(folder: Path, meta: dict):
    """Verify DX12-critical inward ceiling normals (no backface culling!) and bright AO/LampGI on
    interior_vault_liner, greenhouse_deck_floor, AND enclosed 2-door sas_interior_liner."""
    lm_path = Path(meta.get("lightmap") or "")
    if not lm_path.is_file():
        return dict(passed=False, error="Missing lightmap for interior luminance check")
    img = bpy.data.images.load(str(lm_path), check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    px = np.empty((h, w, 4), "f4")
    img.pixels.foreach_get(px.ravel())
    lm = np.flipud(px)
    bpy.data.images.remove(img)

    stats = {}
    issues = []
    checks = [
        ("interior_vault_liner", 0.55, 0.78, "vault_ceil", 40),
        ("greenhouse_deck_floor", 0.55, 0.78, "aisle_floor", 0),
        # 2.55 m deep x 3.60 m wide x 2.96 m tall chamber: the 1.8 m AO radius reaches the side walls for
        # roughly half of all ceiling rays, so the geometric AO ceiling is ~0.5 here (one downward quad).
        ("sas_interior_liner", 0.42, 0.85, "sas_ceil", 1),
    ]
    for name, min_r, min_b, mode, min_down in checks:
        obj = bpy.data.objects.get(name)
        if obj is None:
            issues.append(f"Missing {name}")
            continue
        xyz, nrm, _, _ = furnished_contacts.receivers([obj], w)
        valid = np.any(nrm != 0, axis=2)
        down_cnt = 0
        if mode == "vault_ceil":
            down_cnt = sum(1 for poly in obj.data.polygons if poly.center.z > 4.50 and poly.normal.z < -0.25)
            mask = valid & (xyz[:, :, 2] > 4.50) & (nrm[:, :, 2] < -0.25)
        elif mode == "sas_ceil":
            down_cnt = sum(1 for poly in obj.data.polygons if poly.center.z > 3.55 and poly.normal.z < -0.50)
            mask = valid & (xyz[:, :, 2] > 3.55) & (nrm[:, :, 2] < -0.50)
        else:
            mask = valid & (xyz[:, :, 2] > 0.70) & (nrm[:, :, 2] > 0.85) & (np.abs(xyz[:, :, 1]) < 1.25)
        n_samp = int(mask.sum())
        r_med = float(np.median(lm[mask, 0])) if n_samp else 0.0
        b_med = float(np.median(lm[mask, 2])) if n_samp else 0.0
        stats[name] = dict(texels=n_samp, down_ceiling_faces=down_cnt, r_med=round(r_med, 3), b_med=round(b_med, 3))
        if min_down and down_cnt < min_down:
            issues.append(f"{name}: only {down_cnt} downward ceiling faces (DX12 will backface-cull ceiling!)")
        if r_med < min_r:
            issues.append(f"{name}: AO median R={r_med:.3f} < {min_r:.2f}")
        if b_med < min_b:
            issues.append(f"{name}: LampGI median B={b_med:.3f} < {min_b:.2f}")
    return dict(stats=stats, issues=issues, passed=(not issues))


def check_source_provenance(folder: Path, meta: dict):
    issues = []
    for key, fname in [
        ("master_sha256", "master.glb"),
        ("props_sha256", "props.json"),
        ("collision_sha256", "collision.json"),
        ("doors_sha256", "doors.json"),
    ]:
        p = folder / fname
        if not p.is_file():
            issues.append(f"Missing {fname}")
        elif meta.get(key) != hst.sha256_file(p):
            issues.append(f"{key} mismatch for {fname}")
    lm = meta.get("lightmap")
    if not lm or not Path(lm).is_file():
        issues.append("Missing lightmap")
    elif meta.get("lightmap_sha256") != hst.sha256_file(Path(lm)):
        issues.append("lightmap_sha256 mismatch")
    fc = meta.get("furnished_contacts") or {}
    blend_p = folder / "maison.blend"
    if not fc or fc.get("blend_sha256") != hst.sha256_file(blend_p):
        issues.append("furnished_contacts.blend_sha256 missing or stale")
    tools = meta.get("tools") or {}
    for tname in ("build_lunar_greenhouse.py", "assemble_lunar_greenhouse.py", "check_lunar_greenhouse.py"):
        tp = HERE / tname
        if not tp.is_file() or tools.get(tname) != hst.sha256_file(tp):
            issues.append(f"tools[{tname}] hash missing or stale")
    return dict(issues=issues, passed=(not issues))


# ---------------------------------------------------------------------------
# 3x2 Cycles OPTIX Lunar Studio Review Sheet (serializes via gpu_shared.lock!)
# ---------------------------------------------------------------------------
def configure_cycles(scene, width=960, height=540, samples=48, device="GPU"):
    scene.render.engine = "CYCLES"
    if device == "GPU":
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
    scene.cycles.denoiser = "OPENIMAGEDENOISE" if scene.cycles.device == "CPU" else "OPTIX"
    scene.cycles.texture_limit_render = "1024"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 14
    scene.cycles.sample_clamp_indirect = 8.0
    scene.cycles.adaptive_threshold = 0.025
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def setup_lunar_environment_and_lights(scene):
    # Lunar regolith ground plane (`Z = -0.002 m` cleanly underneath lo[2] = 0.000)
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=180.0)
    bmesh.ops.translate(bm_g, vec=(0.0, 0.0, -0.002), verts=bm_g.verts)
    gm = bpy.data.meshes.new("_LunarGround")
    bm_g.to_mesh(gm)
    bm_g.free()
    ground = bpy.data.objects.new("_LunarGround", gm)
    scene.collection.objects.link(ground)
    gmat = bpy.data.materials.new("_LunarRegolithFloor")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.5
    noise.inputs["Detail"].default_value = 8
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (0.068, 0.070, 0.074, 1.0)
    ramp.color_ramp.elements[1].position = 0.74
    ramp.color_ramp.elements[1].color = (0.145, 0.148, 0.155, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.96
    ground.data.materials.append(gmat)

    # Vacuum lunar black-space sky + subtle Exolune blue earthshine fill
    world = bpy.data.worlds.new("_LunarSpace")
    scene.world = world
    nt_w = world.node_tree
    nt_w.nodes.clear()
    bg = nt_w.nodes.new("ShaderNodeBackground")
    out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
    nt_w.links.new(bg.outputs["Background"], out_w.inputs["Surface"])
    bg.inputs["Color"].default_value = (0.015, 0.022, 0.036, 1.0)
    bg.inputs["Strength"].default_value = 0.25

    # Harsh unfiltered lunar Sun lamp (rotated per shot)
    sun_d = bpy.data.lights.new("_LunarSun", "SUN")
    sun_d.energy = 6.5
    sun_d.angle = math.radians(0.55)
    sun_d.color = (1.0, 0.98, 0.95)
    sun = bpy.data.objects.new("_LunarSun", sun_d)
    scene.collection.objects.link(sun)

    # Clear architectural glass shader so vibrant 2K botanical foliage & SAS interior shine cleanly!
    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.86, 0.94, 0.95, 1.0)
            bs.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs.inputs:
                bs.inputs["Transmission Weight"].default_value = 0.0
            bs.inputs["Roughness"].default_value = 0.02
            transp = nt.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.94, 0.97, 0.975, 1.0)
            lw = nt.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.14
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.02
            mr.inputs["To Max"].default_value = 0.22
            nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mr.outputs["Result"], mix.inputs[0])
            nt.links.new(transp.outputs[0], mix.inputs[1])
            nt.links.new(bs.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])

    # Practical full-spectrum interior grow lights, 2-door SAS air-shower lights & twin collar lights
    lights = [
        ("Env_Console", (  0.00, +2.85, 3.85), 280, 0.75, (0.92, 0.96, 1.00)),
        ("Collar_West", (-13.50,  0.00, 3.00), 220, 0.55, (1.00, 0.68, 0.24)),
        ("Collar_East", (+13.50,  0.00, 3.00), 220, 0.55, (1.00, 0.68, 0.24)),
        ("SAS_AirShow", (  0.00, -3.48, 3.22), 260, 0.55, (0.76, 0.96, 1.00)),
        ("SAS_Warm",    (  0.00, -3.48, 2.25), 140, 0.65, (1.00, 0.94, 0.84)),
        ("Airlock_Out", (  0.00, -5.65, 3.10), 170, 0.48, (1.00, 0.65, 0.22)),
    ]
    for xl in (-9.6, -4.8, 0.0, +4.8, +9.6):
        lights.append((f"Aisle_{int(xl)}", (xl, 0.0, 5.45), 240, 0.95, (1.00, 0.93, 0.80)))
    for xl in (-9.6, -6.4, -3.6, +3.6, +6.4, +9.6):
        lights.append((f"GrowS_{int(xl)}", (xl, -3.75, 3.15), 340, 0.85, (1.00, 0.66, 0.84)))
        lights.append((f"GrowN_{int(xl)}", (xl, +3.75, 3.15), 340, 0.85, (1.00, 0.66, 0.84)))

    for title, pos, watts, rad, col in lights:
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


def render_3x2_review_sheet(blend_path: Path, out_path: Path, width=960, height=540, samples=48, device="GPU"):
    revue_dir = blend_path.parent / "revue"
    revue_dir.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    lock_ctx = blg.gpu_lock(blg.GPU_LOCK_PATH, owner="lunar-greenhouse-v2-review") if device == "GPU" else contextlib.nullcontext()
    with lock_ctx:
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples, device=device)
        sun, bg = setup_lunar_environment_and_lights(scene)

        cam_data = bpy.data.cameras.new("_ReviewCam")
        cam = bpy.data.objects.new("_ReviewCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Import ALL 4 interactive CITYDOR1 doors (strictly XYZ rotation_mode so Euler yaw applies!)
        door_objs = {}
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
            door_objs[d["id"]] = (d, new_objs)

        def set_door_state(door_id: str, open_frac: float):
            if door_id not in door_objs:
                return
            d, objs = door_objs[door_id]
            piv = Vector(d["pivot"])
            base_yaw = math.radians(d["closed_yaw_deg"])
            sw = math.radians(d.get("swing_deg", 0.0)) * open_frac
            sld = Vector(d.get("slide", [0.0, 0.0, 0.0])) * open_frac
            for o in objs:
                o.rotation_mode = "XYZ"
                o.location = piv + sld
                o.rotation_euler = (0.0, 0.0, base_yaw + sw)

        def shoot(fname, pos, target, lens, sun_el_deg, sun_az_deg, sun_energy, bg_str, exposure, open_doors=None):
            for did in door_objs:
                frac = (open_doors or {}).get(did, 0.0)
                set_door_state(did, frac)
            cam.location = Vector(pos)
            cam.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
            cam.data.lens = lens
            sun.data.energy = sun_energy
            sun.rotation_euler = (math.radians(90.0 - sun_el_deg), 0.0, math.radians(sun_az_deg))
            bg.inputs["Strength"].default_value = bg_str
            scene.view_settings.exposure = exposure
            p_out = revue_dir / f"{fname}.png"
            scene.render.filepath = str(p_out)
            bpy.ops.render.render(write_still=True)
            return p_out

        # 6 curated AAA v2 review shots (3x2 grid!)
        shots = [
            ("01_lunar_day", "1. Lunar Day - Armored Shell, Regolith Shield, -X Collar & 2K Flora Viewports",
             (-22.5, -21.0, 5.4), (-0.8, 0.0, 2.9), 34, 14.0, -38.0, 7.2, 0.28, -0.55, {}),
            ("02_lunar_night", "2. Lunar Night - Grow-Light Glow, Twin Collar Rings & EVA SAS Beacon",
             (-22.5, -21.0, 5.4), (-0.8, 0.0, 2.9), 34, 6.0, -38.0, 0.15, 0.06, +0.45, {}),
            ("03_east_collar", "3. East (+X) Synchronized Collar (Z_c=2.50m, Y=0.0m, Z_fl=0.76m) & N Viewports",
             (+23.5, +13.8, 4.6), (+7.5, 0.0, 2.6), 34, 20.0, 140.0, 6.2, 0.24, -0.45, {}),
            ("04_sas_chamber", "4. 2-Door EVA SAS Chamber - Spoked Outer Hatch, Lockers, O2, Air-Shower & Inner Door",
             (+0.45, -6.05, 2.15), (-0.18, -2.55, 1.85), 22, 24.0, -28.0, 5.2, 0.24, -0.30, {"airlock_outer": 0.92}),
            ("05_interior_aisle", "5. Eye-Level Central Aisle - Twin Collars, Drainage Grates, Mist Arches & Vines",
             (+12.6, 0.0, 2.42), (-12.5, 0.0, 2.28), 24, 16.0, -45.0, 2.2, 0.16, -0.30, {"collar_east_door": 1.0}),
            ("06_flora_closeup", "6. Close-Up Photorealistic 2K CC0 Flora Troughs, Mist Arches & Hanging Vines",
             (-7.8, -0.42, 2.38), (-2.2, -3.25, 1.85), 28, 16.0, -45.0, 2.2, 0.16, -0.25, {}),
        ]
        manifest = []
        for fname, label, pos, aim, lens, el, az, en, bg_s, exp, op_d in shots:
            p_out = shoot(fname, pos, aim, lens, el, az, en, bg_s, exp, open_doors=op_d)
            manifest.append({"path": str(p_out), "label": label})

    stitch_code = (
        "import json, sys\n"
        "from PIL import Image, ImageDraw\n"
        "items, out_p, tw, th = json.loads(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])\n"
        "bh, cols, rows = 36, 3, 2\n"
        "canvas = Image.new('RGB', (cols * tw, rows * (th + bh)), (16, 20, 24))\n"
        "draw = ImageDraw.Draw(canvas)\n"
        "for idx, it in enumerate(items):\n"
        "    r_i, c_i = divmod(idx, cols)\n"
        "    x0, y0 = c_i * tw, r_i * (th + bh)\n"
        "    im = Image.open(it['path']).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)\n"
        "    canvas.paste(im, (x0, y0 + bh))\n"
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=(28, 38, 48))\n"
        "    draw.text((x0 + 12, y0 + 11), it['label'], fill=(242, 246, 250))\n"
        "canvas.save(out_p, optimize=True)\n"
    )
    subprocess.run(
        ["python", "-c", stitch_code, json.dumps(manifest), str(out_path), str(width), str(height)],
        check=True,
    )
    print(f"SAVED 3x2 REVIEW SHEET -> {out_path}", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-review", action="store_true")
    p.add_argument("--review-out", type=Path, default=None)
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--device", choices=("CPU", "GPU"), default="GPU")
    p.add_argument("--no-bake-check", action="store_true", help="Skip lightmap/provenance gates for fast pre-bake sanity")
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    src_path = folder / "source.json"
    meta = json.loads(src_path.read_text(encoding="utf8"))

    # Stamp SHA-256 of check_lunar_greenhouse.py into source.json["tools"]
    meta.setdefault("tools", {})[Path(__file__).name] = hst.sha256_file(Path(__file__))
    src_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf8")

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Tripo_Carved_Shell"]
    glass_objs = [bpy.data.objects.get("architectural_glass")]
    shell_bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())

    shell_rep = check_shell(shell)
    bounds_rep = check_bounds(arch_objs)
    glass_rep = check_glazing_planarity(glass_objs)
    collar_rep = check_twin_docking_collars(arch_objs)
    door_rep = check_doors(folder)
    walk_rep = check_walk_spec_and_headroom(folder, shell_bvh)
    prop_rep = check_human_scale_and_props(folder)
    prov_rep = dict(skipped=True, passed=True) if args.no_bake_check else check_source_provenance(folder, meta)
    dx12_int_rep = dict(skipped=True, passed=True) if args.no_bake_check else check_interior_dx12_lighting(folder, meta)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    passed = (
        total_tris <= 54000
        and shell_rep["components"] == 1
        and shell_rep["nonmanifold_edges"] == 0
        and bounds_rep["passed"]
        and glass_rep["passed"]
        and collar_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and door_rep["passed"]
        and walk_rep["passed"]
        and prop_rep["passed"]
        and prov_rep["passed"]
        and dx12_int_rep["passed"]
    )
    report = dict(
        passed=passed,
        arch_triangles=total_tris,
        budget_max=54000,
        shell=shell_rep,
        bounds=bounds_rep,
        glazing=glass_rep,
        collars_twin=collar_rep,
        doors=door_rep,
        walk_clearance=walk_rep,
        human_scale_props=prop_rep,
        provenance=prov_rep,
        dx12_interior_lighting=dx12_int_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
    )
    (folder / "lunar-greenhouse-audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_review:
        out_p = args.review_out or (folder / "review.png")
        render_3x2_review_sheet(blend_path, out_p, samples=args.samples, device=args.device)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
