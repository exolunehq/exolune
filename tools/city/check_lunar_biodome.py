r"""Comprehensive automated geometry, docking collar, glazing planarity, interactive `CITYDOR1`
3-door check, 2-level walkability & stair step audit, DX12 inward-normal & luminous Moon 1 GI
verifier, UV1 conflict check, 1:1 human-scale & botanical flora audit, and 3x2 Cycles OPTIX
review sheet renderer for `lunar_biodome` ("Grand Biodôme Botanique Lunaire").

Usage:
  Audit only:
    blender -b -t 8 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_biodome.py
  Audit + 3x2 Cycles OPTIX review sheet (serializes via G:/ExoluneAssets/gpu_shared.lock):
    blender -b -t 8 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_biodome.py -- \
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

import build_lunar_biodome as blb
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


def check_drum_shell(drum_obj):
    bm = bmesh.new()
    bm.from_mesh(drum_obj.data)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()
    drum_obj.data.calc_loop_triangles()
    return dict(
        triangles=len(drum_obj.data.loop_triangles),
        nonmanifold_edges=nonmanifold,
        boundary_edges=boundary,
        passed=(nonmanifold == 0 and boundary == 0),
    )


def check_bounds(arch_objs):
    pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in arch_objs], axis=0)
    lo, hi = pts.min(0), pts.max(0)
    span = hi - lo
    ground_ok = abs(float(lo[2])) <= 0.002
    exact_ok = (
        abs(float(lo[0]) - blb.TARGET_X_MIN) <= 0.08
        and abs(float(hi[0]) - blb.TARGET_X_MAX) <= 0.08
        and abs(float(lo[1]) - blb.TARGET_Y_MIN) <= 0.08
        and abs(float(hi[1]) - blb.TARGET_Y_MAX) <= 0.08
        and abs(float(hi[2]) - blb.TARGET_Z_MAX) <= 0.08
    )
    return dict(
        lo=[round(float(v), 4) for v in lo],
        hi=[round(float(v), 4) for v in hi],
        span=[round(float(v), 4) for v in span],
        target_lo=[blb.TARGET_X_MIN, blb.TARGET_Y_MIN, blb.TARGET_Z_MIN],
        target_hi=[blb.TARGET_X_MAX, blb.TARGET_Y_MAX, blb.TARGET_Z_MAX],
        ground_datum_ok=ground_ok,
        envelope_ok=exact_ok,
        passed=(ground_ok and exact_ok),
    )


def check_glazing_planarity(glass_obj):
    if not glass_obj:
        return dict(quads=0, tris=0, max_warp_mm=999.0, passed=False)
    mesh = glass_obj.data
    max_warp_mm = 0.0
    quads = 0
    tris = 0
    for poly in mesh.polygons:
        if len(poly.vertices) == 3:
            tris += 1
        elif len(poly.vertices) == 4:
            quads += 1
            pts = [mesh.vertices[vi].co for vi in poly.vertices]
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length > 1e-8:
                n.normalize()
                max_warp_mm = max(max_warp_mm, abs((pts[3] - pts[0]).dot(n)) * 1000.0)
    return dict(
        quads=quads,
        geodesic_tris=tris,
        max_warp_mm=round(max_warp_mm, 4),
        passed=(quads > 0 and tris > 0 and max_warp_mm <= 1.0),
    )


def check_doors(folder: Path):
    dp = folder / "doors.json"
    if not dp.is_file():
        return dict(count=0, passed=False, error="Missing doors.json")
    doc = json.loads(dp.read_text(encoding="utf8"))
    doors = doc.get("doors", [])
    issues = []
    expected_ids = {"biodome_airlock_outer", "biodome_airlock_inner", "biodome_collar_door"}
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


def check_docking_collar(arch_objs):
    """Verify East (+X) pressurized docking collar matches #193/#230/#239 contract & 100% enclosed dark steel."""
    shell_o = bpy.data.objects.get("docking_collar_east_shell")
    liner_o = bpy.data.objects.get("docking_collar_east_liner")
    if not shell_o or not liner_o:
        return dict(passed=False, error="Missing docking_collar_east_shell or liner")
    x_max = float(furnished_contacts.mesh_arrays(shell_o)[0][:, 0].max())
    # Verify interior collar liner stays strictly inside dark-steel outer sleeve (`R <= 1.82 < 2.15 m`, `x <= 12.95 m`)!
    l_pts = furnished_contacts.mesh_arrays(liner_o)[0]
    liner_max_r = float(np.max(np.hypot(l_pts[:, 1] - blb.COLLAR_Y, l_pts[:, 2] - blb.COLLAR_Z_CENTER)))
    liner_max_x = float(l_pts[:, 0].max())
    enclosed_ok = (liner_max_r < blb.COLLAR_R_SLEEVE - 0.15) and (liner_max_x <= blb.COLLAR_RING_FACE_X + 0.02)

    # Verify completely unobstructed collar walkway bore (`X = 11.2 .. 13.8 m` at Y=0, Z=0.76+[0.45, 1.05, 1.65])
    deps = bpy.context.evaluated_depsgraph_get()
    solid_objs = [o for o in arch_objs if o.name not in ("architectural_glass", "hydroponic_pond_water")]
    trees = [BVHTree.FromObject(o, deps) for o in solid_objs]
    blocked = []
    for dz in (0.45, 1.05, 1.65):
        origin = Vector((11.10, 0.0, blb.FLOOR_L1_Z + dz))
        for o, t in zip(solid_objs, trees):
            hit = t.ray_cast(origin, Vector((1.0, 0.0, 0.0)), 3.20)[0]
            if hit is not None:
                blocked.append(f"dz={dz:.2f} hit {o.name} at x={hit.x:.3f}")
    return dict(
        collar_x_max=round(x_max, 4),
        ring_face_x=blb.COLLAR_RING_FACE_X,
        z_center=blb.COLLAR_Z_CENTER,
        floor_z=blb.FLOOR_L1_Z,
        liner_max_r_m=round(liner_max_r, 4),
        liner_max_x_m=round(liner_max_x, 4),
        collar_enclosed_ok=enclosed_ok,
        bore_obstructions=blocked,
        passed=(abs(x_max - blb.TARGET_X_MAX) <= 0.04 and enclosed_ok and not blocked),
    )


def check_walk_spec_and_headroom(folder: Path, arch_objs):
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
    ceil_names = {
        "Biodome_Armor_Drum", "l2_skywalk_soffit", "l2_skywalk_structure",
        "sas_interior_liner", "sas_armor_enclosure", "sas_hardware_steel",
        "docking_collar_east_liner", "docking_collar_east_shell",
        "geodesic_dome_struts", "geodesic_dome_hubs_oculus",
    }
    ceil_trees = [BVHTree.FromObject(o, deps) for o in arch_objs if o.name in ceil_names]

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
                fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.45)), Vector((0, 0, -1)), 0.95)[0]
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

                chits = [t.ray_cast(Vector((p.x, p.y, p.z + 0.95)), Vector((0, 0, 1)), 16.0)[0] for t in ceil_trees]
                zs = [h.z for h in chits if h is not None and h.z > p.z + 0.95]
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

    # Also verify exact architectural stair riser height <= 0.165 m!
    stair_rise_m = (blb.FLOOR_L2_Z - blb.FLOOR_L1_Z) / blb.STAIR_STEPS
    spacing_ok = max_wp_spacing <= 3.50
    headroom_ok = min_headroom >= 2.25
    step_ok = (max_step_m <= 0.165) and (stair_rise_m <= 0.165)

    return dict(
        checked=True,
        no_instances_ok=no_instances_ok,
        max_waypoint_spacing_m=round(max_wp_spacing, 3),
        stair_riser_m=round(stair_rise_m, 4),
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


def check_human_scale_and_botanical_props(folder: Path):
    props_path = folder / "props.json"
    spec_path = folder / "walk_spec.json"
    if not props_path.is_file():
        return dict(props_checked=False, passed=False, error="Missing props.json")
    doc = json.loads(props_path.read_text(encoding="utf8"))
    placements = doc.get("placements", [])
    primary_scales, primary_violations = [], []
    tree_species = set()
    flora_count = 0
    for idx, item in enumerate(placements):
        pid, sc = item["prop"], float(item["scale"])
        if pid in PRIMARY_FURNITURE:
            primary_scales.append(sc)
            if not (0.95 <= sc <= 1.08):
                primary_violations.append(dict(index=idx, prop=pid, scale=sc))
        if pid.startswith("biodome_"):
            tree_species.add(pid)
            flora_count += 1
        elif any(k in pid for k in ("calathea", "fern", "garden_", "potted_plant", "moss_rock")):
            flora_count += 1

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
        pid = item["prop"]
        px, py, pz = map(float, item["pos"])
        # Hanging vines draped off inner skywalk rim & elevated herb tower collars / tabletop accents are non-floor
        if pid == "garden_hanging" or (pz > blb.FLOOR_L2_Z + 0.35) or (blb.FLOOR_L1_Z + 0.35 < pz < blb.FLOOR_L2_Z - 0.35):
            continue
        for rp in route_pts:
            if math.hypot(px - rp.x, py - rp.y) < 0.70 and abs(pz - rp.z) < 0.65:
                blocked_props.append(dict(index=idx, prop=pid, pos=[round(px, 2), round(py, 2), round(pz, 2)]))
                break

    return dict(
        props_checked=True,
        total_props=len(placements),
        botanical_instances=flora_count,
        canopy_tree_species=sorted(tree_species),
        primary_furniture_count=len(primary_scales),
        primary_furniture_violations=primary_violations,
        walkway_encroachments=blocked_props,
        passed=(
            bool(primary_scales)
            and not primary_violations
            and not blocked_props
            and len(tree_species) >= 5
            and flora_count >= 80
        ),
    )


def check_interior_dx12_normals_and_gi(folder: Path, meta: dict):
    """Verify DX12 inward/upward/downward normals, low interior metallic (<=0.10), and luminous Moon 1
    Cycles AO + LampGI (`R_med >= 0.60, B_med >= 0.82`) across L1, L2, Soffit, Drum Liner & 2-Door SAS!"""
    lm_path = Path(meta.get("lightmap") or "")
    if not lm_path.is_file():
        return dict(passed=False, error="Missing lightmap for DX12 GI audit")
    img = bpy.data.images.load(str(lm_path), check_existing=False)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    px = np.empty((h, w, 4), "f4")
    img.pixels.foreach_get(px.ravel())
    lm = np.flipud(px)
    bpy.data.images.remove(img)

    # 1. Verify low interior metallic (`<= 0.10`) on all walkable decks & interior white liners
    metal_issues = []
    profs = meta.get("material_profiles") or {}
    for mname in ("biodome_deck_slate", "biodome_oak_deck", "biodome_interior_white"):
        if mname in profs and float(profs[mname].get("metal", 1.0)) > 0.10:
            metal_issues.append(f"{mname}: metal={profs[mname]['metal']} > 0.10")

    # 2. Verify UV1 receiver texels & normal orientations across every key interior surface
    checks = [
        ("l1_promenade_slate",  "up",     0.60, 0.82),
        ("l1_promenade_oak",    "up",     0.60, 0.82),
        ("l2_skywalk_deck_slate","up",    0.60, 0.82),
        ("l2_skywalk_and_stairs_oak", "up", 0.60, 0.82),
        ("l2_skywalk_soffit",   "down",   0.60, 0.82),
        ("interior_drum_liner", "inward", 0.60, 0.82),
        # Enclosed 2.55 m EVA/decon SAS chamber physical geometric AO floor = 0.42 (matches approved lunar_greenhouse #262)
        ("sas_interior_liner",  "sas_ceil",  0.42, 0.82),
        ("sas_ramp_and_floor",  "sas_floor", 0.42, 0.82),
    ]
    stats = {}
    issues = list(metal_issues)
    for name, mode, min_r, min_b in checks:
        obj = bpy.data.objects.get(name)
        if obj is None:
            issues.append(f"Missing {name}")
            continue
        xyz, nrm, _, _ = furnished_contacts.receivers([obj], w)
        valid = np.any(nrm != 0, axis=2)
        if mode == "up":
            mask = valid & (nrm[:, :, 2] > 0.85) & (xyz[:, :, 2] > 0.70)
        elif mode == "down":
            mask = valid & (nrm[:, :, 2] < -0.85) & (xyz[:, :, 2] > 4.40) & (xyz[:, :, 2] < 4.70)
        elif mode == "inward":
            rad = np.hypot(xyz[:, :, 0], xyz[:, :, 1])
            dot_in = -(xyz[:, :, 0] * nrm[:, :, 0] + xyz[:, :, 1] * nrm[:, :, 1]) / np.maximum(rad, 1e-4)
            mask = valid & (dot_in > 0.70) & (xyz[:, :, 2] > 0.85) & (xyz[:, :, 2] < 4.45)
        elif mode == "sas_ceil":
            mask = valid & (nrm[:, :, 2] < -0.85) & (xyz[:, :, 2] > 3.20) & (xyz[:, :, 2] < 3.45)
        else:  # sas_floor
            mask = valid & (nrm[:, :, 2] > 0.85) & (xyz[:, :, 1] > -11.90) & (xyz[:, :, 1] < -9.20) & (xyz[:, :, 2] > 0.70)

        n_samp = int(mask.sum())
        r_med = float(np.median(lm[mask, 0])) if n_samp else 0.0
        b_med = float(np.median(lm[mask, 2])) if n_samp else 0.0
        stats[name] = dict(texels=n_samp, r_med=round(r_med, 3), b_med=round(b_med, 3))
        if n_samp < 30:
            issues.append(f"{name} ({mode}): only {n_samp} valid interior texels!")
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
    for tname in ("build_lunar_biodome.py", "assemble_lunar_biodome.py", "check_lunar_biodome.py"):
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
    scene.cycles.transparent_max_bounces = 12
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
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=240.0)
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
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 8
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (0.068, 0.070, 0.075, 1.0)
    ramp.color_ramp.elements[1].position = 0.74
    ramp.color_ramp.elements[1].color = (0.145, 0.148, 0.156, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.96
    ground.data.materials.append(gmat)

    world = bpy.data.worlds.new("_LunarSpace")
    scene.world = world
    nt_w = world.node_tree
    nt_w.nodes.clear()
    bg = nt_w.nodes.new("ShaderNodeBackground")
    out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
    nt_w.links.new(bg.outputs["Background"], out_w.inputs["Surface"])
    bg.inputs["Color"].default_value = (0.014, 0.022, 0.036, 1.0)
    bg.inputs["Strength"].default_value = 0.25

    sun_d = bpy.data.lights.new("_LunarSun", "SUN")
    sun_d.energy = 6.8
    sun_d.angle = math.radians(0.55)
    sun_d.color = (1.0, 0.98, 0.95)
    sun = bpy.data.objects.new("_LunarSun", sun_d)
    scene.collection.objects.link(sun)

    # Crisp transparent architectural glass shader so the lush emerald forest shines clearly through the 17 m dome!
    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.86, 0.95, 0.96, 1.0)
            bs.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs.inputs:
                bs.inputs["Transmission Weight"].default_value = 0.0
            bs.inputs["Roughness"].default_value = 0.02
            transp = nt.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.94, 0.975, 0.98, 1.0)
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

    # Reflective dark-blue hydroponic pond water shader for Cycles review
    water = bpy.data.materials.get("arch_water")
    if water and water.node_tree:
        nt = water.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.04, 0.18, 0.28, 1.0)
            bs.inputs["Roughness"].default_value = 0.03
            bs.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs.inputs:
                bs.inputs["Transmission Weight"].default_value = 0.55
            bs.inputs["IOR"].default_value = 1.333

    # Practical full-spectrum interior grow halos, L1 soffit lights, L2 skywalk & SAS decon lighting!
    lights = [
        ("Halo_Top",  ( 0.00,  0.00, 12.10), 4200, 2.20, (1.00, 0.94, 0.82)),
        ("Halo_Mid",  ( 0.00,  0.00,  9.30), 2800, 1.80, (1.00, 0.92, 0.80)),
        ("Canopy",    ( 0.00,  1.20,  6.20), 1600, 1.60, (0.98, 0.95, 0.88)),
        ("Pond_Wash", (+1.40, -3.50,  3.60),  900, 1.10, (0.86, 0.96, 1.00)),
        ("SAS_Int",   ( 0.00, -10.48, 2.85),  480, 0.55, (0.95, 0.96, 1.00)),
        ("SAS_Out",   ( 0.00, -12.60, 2.80),  260, 0.50, (1.00, 0.72, 0.34)),
        ("Collar_In", (+12.10, 0.00,  2.95),  360, 0.55, (1.00, 0.76, 0.44)),
    ]
    for k in range(8):
        ang = math.tau * k / 8.0
        lights.append((f"Prom_{k}", (9.4 * math.cos(ang), 9.4 * math.sin(ang), 3.35), 420, 0.95, (1.00, 0.88, 0.72)))
        lights.append((f"Sky_{k}",  (9.6 * math.cos(ang), 9.6 * math.sin(ang), 7.40), 580, 1.15, (1.00, 0.92, 0.80)))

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

    lock_ctx = blb.gpu_lock(blb.GPU_LOCK_PATH, owner="lunar-biodome-review") if device == "GPU" else contextlib.nullcontext()
    with lock_ctx:
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples, device=device)
        sun, bg = setup_lunar_environment_and_lights(scene)

        cam_data = bpy.data.cameras.new("_ReviewCam")
        cam = bpy.data.objects.new("_ReviewCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Import all 3 interactive CITYDOR1 doors (so we can open/close them per shot cleanly!)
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

        def set_doors(open_ids):
            for did, (d, objs) in door_objs.items():
                piv = Vector(d["pivot"])
                yaw = math.radians(d["closed_yaw_deg"])
                is_open = did in open_ids
                if d["kind"] == "sliding":
                    sld = Vector(d["slide"]) if is_open else Vector((0, 0, 0))
                    for o in objs:
                        o.location = piv + sld
                        o.rotation_euler = (0.0, 0.0, yaw)
                else:
                    sw = math.radians(d["swing_deg"]) if is_open else 0.0
                    for o in objs:
                        o.location = piv
                        o.rotation_euler = (0.0, 0.0, yaw + sw)

        def shoot(fname, pos, target, lens, sun_el_deg, sun_az_deg, sun_energy, bg_str, exposure, open_ids=()):
            set_doors(set(open_ids))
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

        # 6 Curated AAA Review Shots (3x2 grid, exact brief #230!)
        shots = [
            ("01_lunar_day", "1. Lunar Day Hero (17 m Geodesic Glass Dome, Armored Drum, Regolith Skirt & EVA SAS)",
             (-22.0, -32.0, 10.2), (0.0, 0.0, 6.2), 34, 15.0, -36.0, 7.2, 0.28, -0.55, ()),
            ("02_lunar_night", "2. Lunar Night - Lush Glowing Botanical Forest, Grow Halos & Amber Dome Coves",
             (-22.0, -32.0, 10.2), (0.0, 0.0, 6.2), 34, 6.0, -36.0, 0.14, 0.05, +0.40, ()),
            ("03_eva_sas_2door", "3. Close-Up 2-Door EVA SAS Chamber (Grate, Suit Lockers, Decon Ring & Glazed Inner Door)",
             (-0.35, -13.15, 2.35), (+0.42, -9.20, 2.00), 22, 22.0, -25.0, 4.2, 0.20, -0.25, ("biodome_airlock_outer",)),
            ("04_l1_forest_pond", "4. Eye-Level Level 1 Botanical Forest, Reflective Pond, Moss Rocks & Multi-Strata Trees",
             (-1.10, -8.35, 2.44), (+0.65, +1.80, 3.65), 22, 24.0, -40.0, 3.8, 0.22, -0.25, ("biodome_airlock_inner",)),
            ("05_l2_canopy_skywalk", "5. Eye-Level Level 2 Canopy Skywalk (Z=4.9m) Amidst Tree Crowns & Aeroponic Towers",
             (-8.80, -3.40, 6.58), (+2.80, +2.60, 6.20), 22, 24.0, -40.0, 3.8, 0.22, -0.25, ()),
            ("06_east_collar", "6. Synchronized +X Pressurized Docking Collar (Enclosed Dark Steel, Z_c=2.50m, Z_fl=0.76m)",
             (+23.8, -11.8, 4.4), (+11.5, 0.0, 2.5), 34, 22.0, 132.0, 6.5, 0.24, -0.45, ()),
        ]
        manifest = []
        for fname, label, pos, aim, lens, el, az, en, bg_s, exp, op_ids in shots:
            p_out = shoot(fname, pos, aim, lens, el, az, en, bg_s, exp, open_ids=op_ids)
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
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=(26, 38, 46))\n"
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
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    src_path = folder / "source.json"
    meta = json.loads(src_path.read_text(encoding="utf8"))

    # Stamp SHA-256 of check_lunar_biodome.py into source.json["tools"]
    meta.setdefault("tools", {})[Path(__file__).name] = hst.sha256_file(Path(__file__))
    src_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf8")

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    drum = bpy.data.objects["Biodome_Armor_Drum"]
    glass_obj = bpy.data.objects.get("architectural_glass")

    drum_rep = check_drum_shell(drum)
    bounds_rep = check_bounds(arch_objs)
    glass_rep = check_glazing_planarity(glass_obj)
    collar_rep = check_docking_collar(arch_objs)
    door_rep = check_doors(folder)
    walk_rep = check_walk_spec_and_headroom(folder, arch_objs)
    prop_rep = check_human_scale_and_botanical_props(folder)
    prov_rep = check_source_provenance(folder, meta)
    dx12_rep = check_interior_dx12_normals_and_gi(folder, meta)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    passed = (
        total_tris <= 55000
        and drum_rep["passed"]
        and bounds_rep["passed"]
        and glass_rep["passed"]
        and collar_rep["passed"]
        and (uv_conflicts == 0 if has_lm_uv else True)
        and door_rep["passed"]
        and walk_rep["passed"]
        and prop_rep["passed"]
        and prov_rep["passed"]
        and dx12_rep["passed"]
    )
    report = dict(
        passed=passed,
        arch_triangles=total_tris,
        budget_max=55000,
        drum_shell=drum_rep,
        bounds=bounds_rep,
        glazing=glass_rep,
        collar_east=collar_rep,
        doors=door_rep,
        walk_clearance=walk_rep,
        botanical_and_human_scale_props=prop_rep,
        provenance=prov_rep,
        dx12_interior_normals_and_gi=dx12_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
    )
    (folder / "audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_review:
        out_p = args.review_out or (folder / "review.png")
        render_3x2_review_sheet(blend_path, out_p, samples=args.samples, device=args.device)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
