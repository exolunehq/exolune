"""Comprehensive automated geometry, 4-level stairwell & walk-clearance, 4 interactive `CITYDOR1`
doors, glazing planarity, DX12 inward/downward normals & Moon 1 GI lightmap auditor (`audit.json`),
and 6-panel Cycles OPTIX `review.png` renderer for `lunar_control_tower`.

Usage:
  Audit only:
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_control_tower.py
  Audit + 3x2 Cycles OPTIX review sheet (serialized via G:/ExoluneAssets/gpu_shared.lock):
    blender -b -t 6 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_lunar_control_tower.py -- \
      --render-review --review-out <path/to/review.png>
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

TMP_DEFAULT = Path(r"G:/ExoluneAssets/lune-aaa-2026-12-19/tmp")
os.environ["TMP"] = str(TMP_DEFAULT)
os.environ["TEMP"] = str(TMP_DEFAULT)
TMP_DEFAULT.mkdir(parents=True, exist_ok=True)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

import build_lunar_control_tower as blct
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

EXPECTED_DOOR_IDS = {
    "tower_airlock_outer",
    "tower_airlock_inner",
    "tower_collar_door",
    "cab_access_door",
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
        passed=(comps == 1 and nonmanifold == 0 and boundary == 0),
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
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4), passed=(quads >= 30 and max_warp_mm <= 1.0))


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
        req_w = 1.45 if d["id"] == "cab_access_door" else (2.10 if d["id"] == "tower_collar_door" else 1.60)
        if w < req_w - 1e-4:
            issues.append(f"{d['id']}: clear width {w:.3f} m < {req_w:.2f} m")
    return dict(
        count=len(doors),
        ids=[d["id"] for d in doors],
        issues=issues,
        passed=(len(doors) == 4 and not issues),
    )


def check_walk_and_doors(folder: Path):
    col_p = folder / "collision.json"
    spec_p = folder / "walk_spec.json"
    doors_p = folder / "doors.json"
    if not col_p.is_file() or not spec_p.is_file():
        return dict(checked=False, passed=False, error="Missing collision.json or walk_spec.json")
    col = json.loads(col_p.read_text(encoding="utf8"))
    spec = json.loads(spec_p.read_text(encoding="utf8"))
    doors_by_id = {d["id"]: d for d in json.loads(doors_p.read_text(encoding="utf8")).get("doors", [])} if doors_p.is_file() else {}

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

    # Probe exact City::BuildingSurface support (start ray at p.z + 0.35 m going -Z!)
    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            steps = max(4, int(math.ceil(seg_len / 0.15)))
            prev_z = None
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.35)), Vector((0, 0, -1)), 0.85)[0]
                if fh is None:
                    missing_floor.append([round(p.x, 2), round(p.y, 2), round(p.z, 2)])
                else:
                    if prev_z is not None:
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
                if pt_min < 0.32 and len(tight_spots) < 12:
                    tight_spots.append(dict(route=rt["name"], pt=[round(p.x, 2), round(p.y, 2), round(p.z, 2)], clear_m=round(pt_min, 3)))

    # Verify -X pressurized docking collar floor at x = -6.95 m, Y in [-1.0, +1.0], Z = 0.760 m!
    collar_ok = True
    collar_issues = []
    for yc in (-1.00, 0.0, 1.00):
        fh = walk_bvh.ray_cast(Vector((blct.COLLAR_FACE_X + 0.02, yc, blct.Z_L1 + 0.40)), Vector((0, 0, -1)), 0.90)[0]
        if fh is None or abs(fh.z - blct.Z_L1) > 0.015:
            collar_ok = False
            collar_issues.append(f"west collar floor missing/wrong at ({blct.COLLAR_FACE_X + 0.02}, {yc}): {fh}")

    # Verify EVA ramp slope <= 12.0%
    ramp_slope_pct = 100.0 * blct.Z_L1 / (blct.RAMP_X_END - blct.PLAZA_HALF_X)
    ramp_ok = ramp_slope_pct <= 12.0

    # Verify barriers blocked
    barriers_ok, failed_barriers = 0, []
    for bar in spec.get("barriers", []):
        f, t = Vector(bar["from"]), Vector(bar["to"])
        d = t - f
        blocked = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0] is not None
            for dz in (0.45, 0.95, 1.40)
        )
        if blocked:
            barriers_ok += 1
        else:
            failed_barriers.append(bar["name"])

    # Verify all 4 door checks cross their door barrier and are NOT blocked by static walls
    door_checks = spec.get("door_checks", [])
    door_check_issues = []
    for dc in door_checks:
        f, t = Vector(dc["from"]), Vector(dc["to"])
        d = t - f
        static_blocked = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), d.normalized(), d.length)[0] is not None
            for dz in (0.45, 0.95, 1.50)
        )
        if static_blocked:
            door_check_issues.append(f"{dc['name']}: blocked by static wall_triangles")
        drec = doors_by_id.get(dc["name"])
        if drec is None:
            door_check_issues.append(f"{dc['name']}: missing from doors.json")
        else:
            ax, ay = f.x, f.y
            bx, by = t.x, t.y
            cx, cy = drec["barrier"][0]
            dx, dy = drec["barrier"][1]

            def ccw(px, py, qx, qy, rx, ry):
                return (ry - py) * (qx - px) > (qy - py) * (rx - px)

            crosses = (ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy)) and (
                ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy)
            )
            if not crosses:
                door_check_issues.append(f"{dc['name']}: check segment does not cross door barrier")

    # Verify ZERO furniture props obstruct ANY walk route segment across all 4 levels!
    prop_hits = []
    props_p = folder / "props.json"
    if props_p.is_file():
        prop_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.name.startswith("prop_")]
        p_boxes = []
        for o in prop_objs:
            bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
            p_boxes.append((
                o.name,
                min(v.x for v in bb), max(v.x for v in bb),
                min(v.y for v in bb), max(v.y for v in bb),
                min(v.z for v in bb), max(v.z for v in bb),
            ))
        for rt in spec.get("routes", []):
            pts = rt["points"]
            for a, b in zip(pts, pts[1:]):
                va, vb = Vector(a), Vector(b)
                steps = max(3, int(math.ceil((vb - va).length / 0.20)))
                for k in range(steps + 1):
                    p = va.lerp(vb, k / steps)
                    for nm, x0, x1, y0, y1, z0, z1 in p_boxes:
                        if z1 < p.z + 0.10 or z0 > p.z + 1.65:
                            continue
                        dx_p = max(x0 - p.x, 0.0, p.x - x1)
                        dy_p = max(y0 - p.y, 0.0, p.y - y1)
                        if math.hypot(dx_p, dy_p) < 0.24:
                            prop_hits.append(dict(prop=nm, pt=[round(p.x, 2), round(p.y, 2), round(p.z, 2)]))
                            break

    passed = (
        instances_omitted
        and prepend_ok
        and collar_ok
        and ramp_ok
        and not missing_floor
        and min_clear >= 0.34
        and max_step_est <= 0.165
        and not failed_barriers
        and len(door_checks) == 4
        and not door_check_issues
        and not prop_hits
    )
    return dict(
        checked=True,
        instances_omitted=instances_omitted,
        prepend_access_false=prepend_ok,
        ramp_slope_pct=round(ramp_slope_pct, 2),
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
        missing_floor_examples=missing_floor[:6],
        collar_ok=collar_ok,
        collar_issues=collar_issues,
        prop_walk_hits=prop_hits[:8],
        passed=passed,
    )


def check_human_scale(folder: Path):
    pp = folder / "props.json"
    if not pp.is_file():
        return dict(passed=False, error="Missing props.json")
    doc = json.loads(pp.read_text(encoding="utf8"))
    placements = doc.get("placements", [])
    prim_scales, prim_failures = [], []
    for i, pl in enumerate(placements):
        pid, sc = pl["prop"], float(pl.get("scale", 1.0))
        if pid in PRIMARY_FURNITURE:
            prim_scales.append(sc)
            if sc < 0.95 - 1e-6:
                prim_failures.append(dict(index=i, prop=pid, scale=sc, pos=pl["pos"]))
    return dict(
        prop_count=len(placements),
        primary_furniture_count=len(prim_scales),
        primary_furniture_min_scale=round(min(prim_scales), 4) if prim_scales else None,
        primary_furniture_failures=prim_failures,
        passed=(len(prim_scales) >= 8 and not prim_failures),
    )


def check_dx12_normals_and_lightmap(folder: Path, meta: dict):
    """Explicitly verify DX12 backface-culling normals + bright Moon 1 GI across ALL 4 floors & ceilings!"""
    # 1. Floor decks (`interior_floor_decks`) top faces strictly +Z; Ceiling soffits (`interior_ceiling_soffits` +
    #    `cab_interior_ceiling_and_knee`) bottom faces strictly -Z; Collar ivory liner strictly inside R_sleeve!
    floor_up_ok = True
    ceil_down_ok = True
    floor_deck = bpy.data.objects.get("interior_floor_decks")
    ceil_soff = bpy.data.objects.get("interior_ceiling_soffits")
    cab_ceil = bpy.data.objects.get("cab_interior_ceiling_and_knee")
    sas_liner = bpy.data.objects.get("sas_and_collar_ivory_liner")

    # Verify top walkable surfaces at Z = 0.76, 6.20, 12.00, 18.00 have nz > +0.99!
    floor_level_up = {}
    if floor_deck is not None:
        m = floor_deck.data
        m.calc_loop_triangles()
        for lvl, z_fl in [("L1", blct.Z_L1), ("L2", blct.Z_L2), ("L3", blct.Z_L3), ("L4", blct.Z_L4)]:
            nzs = []
            for t in m.loop_triangles:
                cz = sum(m.vertices[vi].co.z for vi in t.vertices) / 3.0
                if abs(cz - z_fl) < 0.03 and abs(t.normal.z) > 0.5:
                    nzs.append(t.normal.z)
            frac = float(np.mean([z > 0.0 for z in nzs])) if nzs else 0.0
            floor_level_up[lvl] = round(frac, 4)
            if frac < 0.99:
                floor_up_ok = False

    # Verify downward ceiling surfaces at Z = 5.92, 11.72, 17.72, 22.80 have nz < -0.99!
    ceil_level_down = {}
    for lvl, obj, z_c in [
        ("L1_ceil", ceil_soff, blct.Z_L2 - blct.SLAB_THICK),
        ("L2_ceil", ceil_soff, blct.Z_L3 - blct.SLAB_THICK),
        ("L3_ceil", ceil_soff, blct.Z_L4 - blct.SLAB_THICK),
        ("L4_ceil", cab_ceil,  blct.Z_CAB_CEIL),
    ]:
        nzs = []
        if obj is not None:
            m = obj.data
            m.calc_loop_triangles()
            for t in m.loop_triangles:
                cz = sum(m.vertices[vi].co.z for vi in t.vertices) / 3.0
                if abs(cz - z_c) < 0.03 and abs(t.normal.z) > 0.5:
                    nzs.append(t.normal.z)
        frac = float(np.mean([z < 0.0 for z in nzs])) if nzs else 0.0
        ceil_level_down[lvl] = round(frac, 4)
        if frac < 0.99:
            ceil_down_ok = False

    # Verify ZERO ivory collar liner pokes outside dark-steel `-X` collar (`R_liner <= 2.02 < 2.15 m`)!
    collar_liner_max_r = 0.0
    if sas_liner is not None:
        for v in sas_liner.data.vertices:
            p = sas_liner.matrix_world @ v.co
            if p.x < -4.20 and abs(p.y - blct.COLLAR_Y) < 2.50:
                r = math.hypot(p.y - blct.COLLAR_Y, p.z - blct.COLLAR_Z_CENTER)
                collar_liner_max_r = max(collar_liner_max_r, r)
    # Ivory must stay strictly inside the dark-steel sleeve wall (outer R_sleeve = 2.15 m) with >= 3 cm armor cover.
    collar_enclosed_ok = collar_liner_max_r <= blct.COLLAR_R_SLEEVE - 0.03

    # Sample baked lightmap R (AO) & B (LampGI) medians on ALL 4 floors & ALL 4 ceilings + SAS!
    lm_stats = {}
    lm_path = Path(meta["lightmap"]) if meta.get("lightmap") else None
    lm_ok = True
    if lm_path and lm_path.is_file():
        # Static architecture BVH (glazing excluded, like the bake) for visibility of sampled surfaces.
        a_verts, a_tris = [], []
        for o in bpy.context.scene.objects:
            if o.type != "MESH" or o.name.startswith("prop_") or not o.data.materials:
                continue
            if str(o.data.materials[0].get("city_material", "")) == "arch_glass":
                continue
            mm = o.data
            mm.calc_loop_triangles()
            base = len(a_verts)
            a_verts.extend([o.matrix_world @ v.co for v in mm.vertices])
            a_tris.extend([tuple(base + i for i in t.vertices) for t in mm.loop_triangles])
        arch_bvh = BVHTree.FromPolygons(a_verts, a_tris, all_triangles=True)
        img = bpy.data.images.load(str(lm_path), check_existing=False)
        w, h = img.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(arr)
        rgba = np.flipud(arr.reshape(h, w, 4))

        def sample_surface(obj, z_target, nz_sign):
            """Dense area-uniform sampling (28 barycentric points per triangle) of VISIBLE open surfaces only:
            floors keep samples with >= 2.0 m clear headroom (excludes under-stair voids & fixture footprints),
            ceilings keep samples with >= 1.5 m clear space below (excludes faces buried in solids)."""
            if obj is None or not obj.data.uv_layers.get("UVLightmap"):
                return None
            m = obj.data
            m.calc_loop_triangles()
            uv_l = m.uv_layers["UVLightmap"]
            rs, bs = [], []
            probe_dir = Vector((0.0, 0.0, float(nz_sign)))
            min_gap = 2.0 if nz_sign > 0 else 1.5
            for t in m.loop_triangles:
                if t.normal.z * nz_sign < 0.5:
                    continue
                P = [obj.matrix_world @ m.vertices[vi].co for vi in t.vertices]
                if abs(sum(p.z for p in P) / 3.0 - z_target) > 0.05:
                    continue
                U = [uv_l.data[li].uv for li in t.loops]
                for i in range(1, 8):
                    for j in range(1, 8 - i):
                        b0, b1 = i / 8.0, j / 8.0
                        b2 = 1.0 - b0 - b1
                        p = b0 * P[0] + b1 * P[1] + b2 * P[2]
                        hit = arch_bvh.ray_cast(p + probe_dir * 0.01, probe_dir, 3.0)
                        gap = hit[3] if hit[0] is not None else 3.0
                        if gap < min_gap:
                            continue
                        u = b0 * U[0].x + b1 * U[1].x + b2 * U[2].x
                        v = b0 * U[0].y + b1 * U[1].y + b2 * U[2].y
                        px = max(0, min(w - 1, int(u * w)))
                        py = max(0, min(h - 1, int((1.0 - v) * h)))
                        rs.append(float(rgba[py, px, 0]))
                        bs.append(float(rgba[py, px, 2]))
            if not rs:
                return None
            return dict(
                R_med=round(float(np.median(rs)), 3),
                B_med=round(float(np.median(bs)), 3),
                samples=len(rs),
            )

        probes = [
            ("L1_floor", floor_deck, blct.Z_L1, +1),
            ("L2_floor", floor_deck, blct.Z_L2, +1),
            ("L3_floor", floor_deck, blct.Z_L3, +1),
            ("L4_floor", floor_deck, blct.Z_L4, +1),
            ("L1_ceil",  ceil_soff,  blct.Z_L2 - blct.SLAB_THICK, -1),
            ("L2_ceil",  ceil_soff,  blct.Z_L3 - blct.SLAB_THICK, -1),
            ("L3_ceil",  ceil_soff,  blct.Z_L4 - blct.SLAB_THICK, -1),
            ("L4_ceil",  cab_ceil,   blct.Z_CAB_CEIL, -1),
            ("SAS_floor", bpy.data.objects.get("sas_dust_trap_grate_floor"), blct.Z_L1, +1),
        ]
        for key, obj, zt, sgn in probes:
            st = sample_surface(obj, zt, sgn)
            lm_stats[key] = st
            if st is None or st["R_med"] < 0.60 or st["B_med"] < 0.82:
                lm_ok = False
        bpy.data.images.remove(img)
    else:
        lm_ok = False

    return dict(
        floor_level_up=floor_level_up,
        ceil_level_down=ceil_level_down,
        collar_liner_max_r_m=round(collar_liner_max_r, 3),
        collar_enclosed_ok=collar_enclosed_ok,
        lightmap_levels=lm_stats,
        lightmap_ok=lm_ok,
        passed=(floor_up_ok and ceil_down_ok and collar_enclosed_ok and lm_ok),
    )


# ---------------------------------------------------------------------------
# 6-Panel Cycles OPTIX Studio & Lunar Review Sheet (GPU Lock!)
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
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 10
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"


def setup_lunar_scene_and_lights(scene):
    # Dark lunar basaltic regolith ground plane at Z = 0.000
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=40, y_subdivisions=40, size=240.0, location=(0.0, 0.0, -0.004))
    ground = bpy.context.active_object
    ground.name = "_LunarGround"
    gmat = bpy.data.materials.new("_LunarGroundMat")
    nt = gmat.node_tree
    bs = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.26
    noise.inputs["Detail"].default_value = 8.0
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.08, 0.082, 0.088, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (0.18, 0.184, 0.192, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
    bs.inputs["Roughness"].default_value = 0.94
    ground.data.materials.append(gmat)

    world = bpy.data.worlds.new("_LunarSpaceWorld")
    scene.world = world
    nt_w = world.node_tree
    nt_w.nodes.clear()
    bg = nt_w.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.035, 0.048, 0.072, 1.0)
    bg.inputs["Strength"].default_value = 0.20
    out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
    nt_w.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    sun_d = bpy.data.lights.new("_LunarSun", "SUN")
    sun_d.energy = 7.5
    sun_d.angle = math.radians(0.60)
    sun_d.color = (1.0, 0.98, 0.95)
    sun = bpy.data.objects.new("_LunarSun", sun_d)
    scene.collection.objects.link(sun)

    # Crisp clear architectural glazing shader for Cycles review
    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt_g = glass.node_tree
        bs_g = nt_g.nodes.get("Principled BSDF")
        if bs_g:
            bs_g.inputs["Base Color"].default_value = (0.82, 0.92, 0.96, 1.0)
            bs_g.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs_g.inputs:
                bs_g.inputs["Transmission Weight"].default_value = 0.0
            bs_g.inputs["Roughness"].default_value = 0.03
            transp = nt_g.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.88, 0.94, 0.97, 1.0)
            lw = nt_g.nodes.new("ShaderNodeLayerWeight")
            lw.inputs["Blend"].default_value = 0.16
            mr = nt_g.nodes.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 0.05
            mr.inputs["To Max"].default_value = 0.34
            nt_g.links.new(lw.outputs["Facing"], mr.inputs["Value"])
            mix = nt_g.nodes.new("ShaderNodeMixShader")
            nt_g.links.new(mr.outputs["Result"], mix.inputs[0])
            nt_g.links.new(transp.outputs[0], mix.inputs[1])
            nt_g.links.new(bs_g.outputs[0], mix.inputs[2])
            nt_g.links.new(mix.outputs[0], nt_g.nodes["Material Output"].inputs["Surface"])

    # Practical luminous interior lighting across SAS + all 4 levels!
    for title, pos, watts, rad, col in [
        ("Int_SAS",      ( 0.00, -5.58,  2.80),  420, 0.55, (0.84, 0.95, 1.00)),
        ("Int_Collar",   (-5.50,  0.00,  2.75),  380, 0.65, (1.00, 0.72, 0.36)),
        ("Int_L1_Hub",   ( 0.00,  0.00,  4.80), 1050, 1.35, (1.00, 0.78, 0.44)),
        ("Int_L1_Low",   ( 0.00,  0.00,  2.55),  650, 1.00, (1.00, 0.80, 0.48)),
        ("Int_L2_Hub",   ( 0.00,  0.00, 10.60), 1050, 1.35, (0.80, 0.94, 1.00)),
        ("Int_L2_Srv",   ( 1.90,  0.00,  8.50),  580, 0.90, (0.72, 0.92, 1.00)),
        ("Int_L3_Hub",   ( 0.00,  0.00, 16.60), 1050, 1.35, (1.00, 0.84, 0.54)),
        ("Int_L3_Brf",   ( 0.50,  0.20, 14.30),  620, 1.00, (1.00, 0.86, 0.58)),
        ("Int_L4_Halo",  ( 0.00,  0.00, 21.85), 1850, 1.80, (1.00, 0.84, 0.56)),
        ("Int_L4_Holo",  ( 0.00,  0.00, 19.60),  920, 1.10, (0.48, 0.92, 1.00)),
        ("Int_L4_E",     ( 4.10,  0.00, 20.50),  720, 1.20, (1.00, 0.82, 0.52)),
        ("Int_L4_W",     (-4.10,  0.00, 20.50),  720, 1.20, (1.00, 0.82, 0.52)),
        ("Int_L4_S",     ( 0.00, -4.10, 20.50),  720, 1.20, (1.00, 0.82, 0.52)),
        ("Int_L4_N",     ( 0.00,  4.10, 20.50),  720, 1.20, (1.00, 0.82, 0.52)),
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


def render_review_sheet(blend_path: Path, out_sheet: Path, width=960, height=540, samples=52):
    proofs_dir = blend_path.parent / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    out_sheet.parent.mkdir(parents=True, exist_ok=True)

    with blct.gpu_lock(blct.GPU_LOCK_PATH, owner="lunar-control-tower-review"):
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        sun, bg = setup_lunar_scene_and_lights(scene)

        cam_data = bpy.data.cameras.new("_ReviewCam")
        cam = bpy.data.objects.new("_ReviewCam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam

        # Import all 4 interactive CITYDOR1 doors (strictly set rotation_mode='XYZ' after glTF import!)
        doors_doc = json.loads((blend_path.parent / "doors.json").read_text(encoding="utf8"))
        door_objs = {}
        for d in doors_doc.get("doors", []):
            before = set(scene.objects)
            bpy.ops.import_scene.gltf(filepath=d["glb"])
            new_objs = [o for o in scene.objects if o not in before and o.type == "MESH"]
            piv = Vector(d["pivot"])
            yaw = math.radians(d["closed_yaw_deg"])
            for o in new_objs:
                o.parent = None
                o.rotation_mode = "XYZ"
                o.location = piv
                o.rotation_euler = (0.0, 0.0, yaw)
                o.scale = (1.0, 1.0, 1.0)
                for slot in o.material_slots:
                    if slot.material and slot.material.name.startswith("arch_glass"):
                        slot.material = bpy.data.materials.get("arch_glass", slot.material)
            door_objs[d["id"]] = (new_objs, d)

        def set_door_open(did, frac):
            objs, d = door_objs[did]
            piv = Vector(d["pivot"])
            sl = Vector(d["slide"]) * frac
            for o in objs:
                o.location = piv + sl

        def shoot(fname, pos, target, lens, sun_el_deg, sun_az_deg, sun_energy, bg_str, exposure, open_doors=None):
            for did in door_objs:
                set_door_open(did, 0.0)
            for did, fr in (open_doors or {}).items():
                set_door_open(did, fr)
            cam.location = Vector(pos)
            cam.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
            cam.data.lens = lens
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

        # Exact 6 panels required by brief (#229)!
        shots = [
            (
                "01_day_hero_28m",
                "1. Harsh Lunar Day · 28 m Hero Silhouette (4 Buttresses, Gold-MLI, 13.6 m Cab, -X Collar & -Y SAS)",
                (-28.0, -34.0, 13.5), (0.0, 0.0, 13.4), 32, 22.0, -40.0, 8.5, 0.24, -0.45, {},
            ),
            (
                "02_night_glow_28m",
                "2. Lunar Night Glow · Vertical Amber Bars, 360-deg ATC Cab, Cyan Telemetry & 28 m Red Strobes",
                (26.0, -35.0, 12.0), (0.0, 0.0, 13.6), 32, 4.0, -55.0, 0.7, 0.07, 0.35, {},
            ),
            (
                "03_sas_2door_closeup",
                "3. Close-Up -Y 2-Door Pressurized EVA SAS (Vault Hatch Open -> Grated Deck, O2 Manifold, Shower & Inner Door)",
                (0.35, -9.85, 2.25), (0.0, -4.40, 1.92), 26, 18.0, -35.0, 6.5, 0.20, -0.20,
                {"tower_airlock_outer": 0.95},
            ),
            (
                "04_int_levels_stair",
                "4. Interior Eye 1.68 m · Level 2 Telemetry Server Racks, Illuminated Helical Stairwell & Glass Balustrade",
                (1.10, -2.55, blct.Z_L2 + 1.68), (0.65, 2.80, blct.Z_L2 + 1.65), 18, 18.0, -45.0, 3.5, 0.14, -0.10, {},
            ),
            (
                "05_int_level4_360_cab",
                "5. Level 4 360-deg Flight-Control Cab (Z=19.68 m) · Holo-Table, Wrap-Around ATC Consoles & Angled Viewports",
                (-4.05, 1.55, blct.Z_L4 + 1.68), (2.60, -2.70, blct.Z_L4 + 1.20), 18, 18.0, -45.0, 4.5, 0.14, -0.15,
                {"cab_access_door": 0.90},
            ),
            (
                "06_aerial_34_crown",
                "6. Aerial 3/4 Overview · Phased-Array Radome, Parabolic Dish, 28 m Spire, -X Collar & 16x16 m Plinth",
                (-26.0, 26.0, 31.0), (0.0, 0.0, 15.0), 34, 24.0, 132.0, 8.0, 0.24, -0.40, {},
            ),
        ]
        rendered = []
        for fname, label, pos, aim, lens, el, az, en, bgs, exp, od in shots:
            p_out = shoot(fname, pos, aim, lens, el, az, en, bgs, exp, open_doors=od)
            rendered.append({"path": str(p_out), "label": label})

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
        "    draw.rectangle([x0, y0, x0 + tw - 1, y0 + bh - 1], fill=(26, 32, 40))\n"
        "    draw.text((x0 + 12, y0 + 11), it['label'], fill=(246, 212, 146))\n"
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
    p.add_argument("--samples", type=int, default=52)
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    meta = json.loads((folder / "source.json").read_text(encoding="utf8"))

    assert meta["id"] == "lunar_control_tower" and meta["floors"] == 4

    lo, hi = meta["bounds_z_up"]
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    bounds_ok = (
        abs(lo[0] + blct.HALF_XY) <= 0.02
        and abs(hi[0] - blct.HALF_XY) <= 0.02
        and abs(lo[1] + blct.HALF_XY) <= 0.02
        and abs(hi[1] - blct.HALF_XY) <= 0.02
        and abs(lo[2]) <= 0.005
        and abs(hi[2] - blct.Z_MAX) <= 0.02
    )

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Tower_Core_Armor_Shell"]
    glass_objs = [
        o for o in arch_objs
        if o.data.materials and str(o.data.materials[0].get("city_material", "")) == "arch_glass"
    ]

    shell_rep = check_shell(shell)
    glass_rep = check_glazing_planarity(glass_objs)
    door_rep = check_doors(folder)
    walk_rep = check_walk_and_doors(folder)
    human_scale_rep = check_human_scale(folder)
    dx12_rep = check_dx12_normals_and_lightmap(folder, meta)

    has_lm_uv = any(o.data.uv_layers.get("UVLightmap") is not None for o in arch_objs)
    if has_lm_uv:
        _, _, seams, uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)
        n_seams = len(seams)
    else:
        n_seams, uv_conflicts = 0, -1

    hash_issues = []
    if sha256_file(folder / "master.glb") != meta.get("master_sha256"):
        hash_issues.append("master.glb")
    if meta.get("blend_sha256") and sha256_file(folder / "master.blend") != meta.get("blend_sha256"):
        hash_issues.append("master.blend")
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
        and total_tris <= blct.MAX_LOD0_TRIS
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
        budget_limit=blct.MAX_LOD0_TRIS,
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
    (folder / "audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_review:
        out_sheet = args.review_out or (folder / "review.png")
        render_review_sheet(blend_path, out_sheet, samples=args.samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
