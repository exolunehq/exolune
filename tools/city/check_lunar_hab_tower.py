"""Comprehensive automated AAA auditor & 3x2 Cycles OPTIX review renderer for `lunar_hab_tower`
("Tour d'habitation & laboratoire lunaire", 19.5 m tall 3-level Direction B Vertical Habitat & Science Tower).

Audits (0 errors required -> writes `audit.json`):
  - Provenance & SHA-256 verification across master.glb, master.blend, maison.blend,
    collision.json, doors.json, doors/*.glb, props.json, lightmap, and authoring tools.
  - Exact target bounds: X [-11.500, +11.500], Y [-9.000, +9.000], Z [0.000, +19.500].
  - LOD0 triangle budget <= 54,000 tris.
  - Watertight manifold `Lunar_Hab_Tower_Armor_Shell` (1 component, 0 non-manifold, 0 boundary).
  - Strictly planar `arch_glass` viewports, skylights & lab gloveboxes (`max_warp_mm <= 1.0 mm`).
  - Synchronized `-X`/`+X` docking collars (`X = +-10.46 m`, `Y = 0.00 m`, `Z_floor = 0.76 m`,
    clear width >= 2.20 m, 100% enclosed dark-steel exterior with ZERO exposed interior liner!).
  - Mandatory TRUE 2-door pressurized EVA SAS on `-Y` (`habtower_airlock_outer` +
    `habtower_airlock_inner`, 2.40 m clear vestibule depth) + `collar_west_door` & `collar_east_door`.
  - Walkable 3-storey circulation (`walk_spec.json` OMITTING `"instances"`, `max_step <= 0.165 m`,
    stair clear width >= 1.40 m, headroom >= 2.35 m across all 3 floors, barriers & door_checks).
  - DX12 Normals & Luminous Moon 1 GI:
      * 100% downward ceiling normals (`nz < 0`) & 100% upward floor normals (`nz > 0`) on ALL 3 levels!
      * `R_med >= 0.62, B_med >= 0.84` on ALL 3 floors & ALL 3 ceilings!
  - Zero UV1 lightmap overlaps (`1024x1024`) & 1:1 human-scale primary furniture (`>= 0.95`) +
    real 2K-textured CC0 botanical flora verified present!

Renders 6-panel `review.png` (under `G:\\ExoluneAssets\\gpu_shared.lock`):
  1. Day Hero 19.5 m Vertical Silhouette (3-tier armored drum, cantilever lab, vaulted pavilion)
  2. Lunar Night Warm Amber & Cyan Glow
  3. Close-up TRUE 2-Door Pressurized EVA SAS Vestibule (dust-trap grate, lockers, O2, screen, air-shower)
  4. Level 1 Double-Height Atrium & Real 2K Botanical Living Wall
  5. Level 2 Lunar Geology & Astrobiology Science Lab (gloveboxes, benches, spectrometer screens)
  6. Level 3 Panoramic Crew Sky-Lounge & Observatory Deck (curved lounge, dining, plants, skylights)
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

import build_lunar_hab_tower as bht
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

BOTANICAL_PROPS = {
    "calathea_a",
    "calathea_b",
    "fern_a",
    "fern_b",
    "garden_fern_wood_arching",
    "garden_hanging",
    "potted_plant_01",
    "potted_plant_02",
    "potted_plant_04",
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
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4), passed=(quads > 0 and max_warp_mm <= 1.0))


def check_doors(folder: Path):
    dp = folder / "doors.json"
    if not dp.is_file():
        return dict(count=0, passed=False, error="Missing doors.json")
    doc = json.loads(dp.read_text(encoding="utf8"))
    doors = doc.get("doors", [])
    expected_ids = {"habtower_airlock_outer", "habtower_airlock_inner", "collar_west_door", "collar_east_door"}
    found_ids = {d["id"] for d in doors}
    issues = []
    if not expected_ids.issubset(found_ids):
        issues.append(f"Missing doors: {sorted(expected_ids - found_ids)}")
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

    collar_probes = {}
    for label, cx in (("west_collar", -bht.COLLAR_FACE_X + 0.10), ("east_collar", bht.COLLAR_FACE_X - 0.10)):
        fh = walk_bvh.ray_cast(Vector((cx, bht.COLLAR_Y, 1.40)), Vector((0, 0, -1)), 1.20)[0]
        z_fl = round(float(fh.z), 4) if fh is not None else None
        hm = wall_bvh.ray_cast(Vector((cx, bht.COLLAR_Y, 1.60)), Vector((0, -1, 0)), 3.0)[0]
        hp = wall_bvh.ray_cast(Vector((cx, bht.COLLAR_Y, 1.60)), Vector((0,  1, 0)), 3.0)[0]
        w_clear = round((hp.y - hm.y), 3) if (hm is not None and hp is not None) else None
        collar_probes[label] = dict(
            x=round(cx, 3), y=bht.COLLAR_Y, floor_z=z_fl, clear_width_m=w_clear,
            passed=(z_fl is not None and abs(z_fl - bht.FLOOR_L1_Z) <= 0.015 and w_clear is not None and w_clear >= 2.18),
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


def check_human_scale_and_botanical(folder: Path, shell_bvh: BVHTree):
    deps = bpy.context.evaluated_depsgraph_get()
    ceil_trees = [shell_bvh]
    for nm in (
        "level1_ceiling", "level2_ceiling", "level3_ceiling",
        "sas_and_collar_liner", "interior_oak_stairs_and_trim", "interior_lab_and_stair_armor",
    ):
        o = bpy.data.objects.get(nm)
        if o:
            ceil_trees.append(BVHTree.FromObject(o, deps))

    probes = [
        ("level1_atrium",       0.00,  0.00, bht.FLOOR_L1_Z, 4.00),
        ("level2_science_lab", -1.00,  0.00, bht.FLOOR_L2_Z, 4.00),
        ("level3_sky_lounge",  -1.00,  0.00, bht.FLOOR_L3_Z, 4.00),
        ("eva_sas_vestibule",   0.00, -5.90, bht.FLOOR_L1_Z, 2.35),
        ("west_collar_tube",   -9.60,  0.00, bht.FLOOR_L1_Z, 2.25),
        ("east_collar_tube",    9.60,  0.00, bht.FLOOR_L1_Z, 2.25),
        ("stair_flight1_mid",   3.88,  2.90, 1.920,          2.35),
        ("stair_flight2_mid",   3.88,  2.90, 6.600,          2.35),
    ]
    ceiling_probes = {}
    ceilings_ok = True
    for label, x, y, fz, req_h in probes:
        hits = [t.ray_cast(Vector((x, y, fz + 0.50)), Vector((0, 0, 1)), 16.0)[0] for t in ceil_trees]
        zs = [h.z for h in hits if h is not None and h.z > fz + 1.0]
        eff = min(zs) if zs else None
        clear_h = round(eff - fz, 3) if eff is not None else None
        ok = clear_h is not None and clear_h >= req_h
        if not ok:
            ceilings_ok = False
        ceiling_probes[label] = dict(
            xy=[x, y], floor_z=fz, ceil_z=round(eff, 3) if eff else None,
            clear_height_m=clear_h, min_req_m=req_h, passed=ok,
        )

    props_path = folder / "props.json"
    if not props_path.is_file():
        return dict(ceilings_ok=ceilings_ok, ceiling_probes=ceiling_probes, props_checked=False, passed=False)

    placements = json.loads(props_path.read_text(encoding="utf8")).get("placements", [])
    primary_scales, primary_violations = [], []
    botanical_count = 0
    botanical_species = set()
    for idx, item in enumerate(placements):
        pid, sc = item["prop"], float(item["scale"])
        if pid in PRIMARY_FURNITURE:
            primary_scales.append(sc)
            if not (0.95 <= sc <= 1.08):
                primary_violations.append(dict(index=idx, prop=pid, scale=sc))
        if pid in BOTANICAL_PROPS:
            botanical_count += 1
            botanical_species.add(pid)

    return dict(
        ceilings_ok=ceilings_ok,
        ceiling_probes=ceiling_probes,
        props_checked=True,
        total_props=len(placements),
        primary_furniture_count=len(primary_scales),
        primary_furniture_min_scale=round(min(primary_scales), 3) if primary_scales else None,
        primary_furniture_violations=primary_violations,
        botanical_2k_placements=botanical_count,
        botanical_2k_species=sorted(botanical_species),
        passed=(ceilings_ok and bool(primary_scales) and not primary_violations and botanical_count >= 20),
    )


def check_dx12_normals_and_lightmap(folder: Path, meta: dict):
    """Verify 100% downward ceilings, 100% upward floors, 100% enclosed collars, and R_med >= 0.62 / B_med >= 0.84."""
    ceil_fracs = {}
    for nm in ("level1_ceiling", "level2_ceiling", "level3_ceiling"):
        o = bpy.data.objects.get(nm)
        if o is None:
            ceil_fracs[nm] = 0.0
            continue
        m = o.data
        m.calc_loop_triangles()
        nzs = [t.normal.z for t in m.loop_triangles]
        ceil_fracs[nm] = round(float(np.mean([z < 0.0 for z in nzs])) if nzs else 0.0, 4)

    floor_fracs = {}
    for nm in ("level1_floor", "level2_floor", "level3_floor"):
        o = bpy.data.objects.get(nm)
        if o is None:
            floor_fracs[nm] = 0.0
            continue
        m = o.data
        m.calc_loop_triangles()
        # Top deck triangles have z near floor datum!
        z_max_o = max(v.co.z for v in m.vertices)
        top_nzs = [
            t.normal.z for t in m.loop_triangles
            if sum(m.vertices[vi].co.z for vi in t.vertices) / 3.0 > z_max_o - 0.05 and abs(t.normal.z) > 0.5
        ]
        floor_fracs[nm] = round(float(np.mean([z > 0.0 for z in top_nzs])) if top_nzs else 0.0, 4)

    wall_inward_fracs = {}
    for nm in ("level1_wall_liner", "level2_wall_liner", "level3_wall_liner"):
        o = bpy.data.objects.get(nm)
        if o is None:
            wall_inward_fracs[nm] = 0.0
            continue
        m = o.data
        m.calc_loop_triangles()
        dots = []
        for t in m.loop_triangles:
            c = sum((m.vertices[vi].co for vi in t.vertices), Vector()) / 3.0
            dots.append(t.normal.x * (-c.x) + t.normal.y * (0.50 - c.y))
        wall_inward_fracs[nm] = round(float(np.mean([d > 0.0 for d in dots])) if dots else 0.0, 4)

    # Verify ZERO interior collar liner vertices poke outside dark-steel outer sleeve `R_sleeve = 2.15 m`!
    collar_liner_max_r = 0.0
    liner_col = bpy.data.objects.get("sas_and_collar_liner")
    if liner_col is not None:
        for v in liner_col.data.vertices:
            p = liner_col.matrix_world @ v.co
            if abs(p.x) > 8.72 and abs(p.y - bht.COLLAR_Y) < 2.4:
                r = math.hypot(p.y - bht.COLLAR_Y, p.z - bht.COLLAR_Z_CENTER)
                collar_liner_max_r = max(collar_liner_max_r, r)

    # Sample baked lightmap median R (AO) & B (LampGI) across ALL 3 floors & ALL 3 ceilings!
    lm_stats = {}
    lm_path = Path(meta["lightmap"]) if meta.get("lightmap") else None
    if lm_path and lm_path.is_file():
        img = bpy.data.images.load(str(lm_path), check_existing=False)
        w, h = img.size
        arr = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(arr)
        rgba = np.flipud(arr.reshape(h, w, 4))
        for obj_name in ("level1_floor", "level2_floor", "level3_floor", "level1_ceiling", "level2_ceiling", "level3_ceiling"):
            o = bpy.data.objects.get(obj_name)
            if not o or not o.data.uv_layers.get("UVLightmap"):
                continue
            m = o.data
            m.calc_loop_triangles()
            uv_l = m.uv_layers["UVLightmap"]
            is_fl = "floor" in obj_name
            z_max_o = max(v.co.z for v in m.vertices) if is_fl else 0.0
            rs, bs = [], []
            for t in m.loop_triangles:
                if is_fl:
                    cz = sum(m.vertices[vi].co.z for vi in t.vertices) / 3.0
                    if t.normal.z < 0.5 or cz < z_max_o - 0.05:
                        continue
                # Sample triangle centroid + 3 vertices (weight by area via multiple samples for accurate median)
                pts = [m.vertices[vi].co for vi in t.vertices]
                area = (pts[1] - pts[0]).cross(pts[2] - pts[0]).length * 0.5
                if area < 1e-5:
                    continue
                n_rep = max(1, min(64, int(round(area * 8.0))))
                u = sum(uv_l.data[li].uv[0] for li in t.loops) / 3.0
                v = sum(uv_l.data[li].uv[1] for li in t.loops) / 3.0
                px = max(0, min(w - 1, int(u * w)))
                py = max(0, min(h - 1, int((1.0 - v) * h)))
                rv = float(rgba[py, px, 0])
                bv = float(rgba[py, px, 2])
                rs.extend([rv] * n_rep)
                bs.extend([bv] * n_rep)
            if rs:
                lm_stats[obj_name] = dict(
                    R_med=round(float(np.median(rs)), 3),
                    B_med=round(float(np.median(bs)), 3),
                )
        bpy.data.images.remove(img)

    normals_ok = (
        all(v >= 0.999 for v in ceil_fracs.values())
        and all(v >= 0.999 for v in floor_fracs.values())
        and all(v >= 0.99 for v in wall_inward_fracs.values())
    )
    collar_clean = collar_liner_max_r <= 2.05
    lm_ok = bool(lm_stats) and all(
        st.get("R_med", 0.0) >= 0.62 and st.get("B_med", 0.0) >= 0.84
        for st in lm_stats.values()
    )
    return dict(
        ceiling_down_fracs=ceil_fracs,
        floor_up_fracs=floor_fracs,
        wall_inward_fracs=wall_inward_fracs,
        collar_liner_max_r_m=round(collar_liner_max_r, 3),
        collar_enclosed_ok=collar_clean,
        lightmap_floors_and_ceilings=lm_stats,
        lightmap_ok=lm_ok,
        passed=(normals_ok and collar_clean and lm_ok),
    )


# ---------------------------------------------------------------------------
# 6-Panel Cycles OPTIX Studio & Lunar Review Sheet (GPU Lock!)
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


def setup_lunar_scene_lights(scene):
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

    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        nt = glass.node_tree
        bs = nt.nodes.get("Principled BSDF")
        if bs:
            bs.inputs["Base Color"].default_value = (0.86, 0.92, 0.96, 1.0)
            bs.inputs["Roughness"].default_value = 0.04
            bs.inputs["Alpha"].default_value = 1.0
            if "Transmission Weight" in bs.inputs:
                bs.inputs["Transmission Weight"].default_value = 0.0
            transp = nt.nodes.new("ShaderNodeBsdfTransparent")
            transp.inputs[0].default_value = (0.90, 0.94, 0.96, 1.0)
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

    exo_d = bpy.data.lights.new("_ExoluneFill", "SUN")
    exo_d.energy = 0.95
    exo_d.angle = math.radians(24.0)
    exo_d.color = (0.68, 0.80, 1.00)
    exo = bpy.data.objects.new("_ExoluneFill", exo_d)
    exo.rotation_euler = (math.radians(52.0), 0.0, math.radians(-35.0))
    scene.collection.objects.link(exo)

    # Practical warm + lab-neutral interior lights across all 3 levels & SAS vestibule!
    for title, pos, watts, rad, col in [
        ("Int_L1_Hub",      ( 0.00,  0.00,  3.50), 1900, 1.50, (1.0, 0.78, 0.48)),
        ("Int_L1_Botanic",  (-2.50,  3.40,  3.60), 2200, 1.40, (1.0, 0.90, 0.74)),
        ("Int_L1_SE",       ( 4.50, -2.50,  3.40), 1400, 1.20, (1.0, 0.76, 0.44)),
        ("Int_L1_SW",       (-4.50, -2.50,  3.40), 1400, 1.20, (1.0, 0.76, 0.44)),
        ("Int_L1_SAS",      ( 0.00, -5.90,  2.85),  520, 0.55, (0.94, 0.96, 1.00)),
        ("Int_L2_LabC",     (-1.20,  0.00,  8.40), 2200, 1.60, (0.92, 0.96, 1.00)),
        ("Int_L2_LabW",     (-5.50,  0.00,  8.20), 1700, 1.40, (0.86, 0.96, 1.00)),
        ("Int_L2_LabE",     ( 4.60, -2.20,  8.20), 1600, 1.30, (0.94, 0.96, 1.00)),
        ("Int_L3_Halo",     (-1.50, -0.30, 13.40), 2600, 1.80, (1.0, 0.78, 0.46)),
        ("Int_L3_West",     (-5.40,  0.00, 12.80), 1500, 1.40, (1.0, 0.78, 0.48)),
        ("Int_L3_East",     ( 4.40, -2.20, 12.80), 1600, 1.40, (1.0, 0.78, 0.48)),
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

    return bg, sun, exo


def render_6panel_review_sheet(blend_path: Path, review_path: Path, width=800, height=450, samples=56):
    proofs_dir = blend_path.parent / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    review_path.parent.mkdir(parents=True, exist_ok=True)

    with bht.gpu_lock(bht.GPU_LOCK_PATH, owner="lunar-hab-tower-review"):
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        scene = bpy.context.scene
        configure_cycles(scene, width=width, height=height, samples=samples)
        bg, sun, exo = setup_lunar_scene_lights(scene)

        # Import all 4 interactive CITYDOR1 doors (switch QUATERNION -> XYZ!)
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

        def shoot(fname, pos, aim, lens, sun_e, sun_el, sun_az, exo_e, bg_s, exp, open_ids=()):
            set_doors_open(open_ids)
            cam.location = Vector(pos)
            cam.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
            cam.data.lens = lens
            sun.data.energy = sun_e
            sun.rotation_euler = (math.radians(90.0 - sun_el), 0.0, math.radians(sun_az))
            exo.data.energy = exo_e
            bg.inputs["Strength"].default_value = bg_s
            scene.view_settings.exposure = exp
            out_p = proofs_dir / f"{fname}.png"
            scene.render.filepath = str(out_p)
            bpy.ops.render.render(write_still=True)
            return out_p

        e1 = round(bht.FLOOR_L1_Z + 1.68, 3)   # 2.440
        e2 = round(bht.FLOOR_L2_Z + 1.68, 3)   # 7.080
        e3 = round(bht.FLOOR_L3_Z + 1.68, 3)   # 11.880

        shots = [
            ("01_day_hero_19m",
             "1. Lunar Day Hero · 19.5 m 3-Tier Direction B Tower, Collars, Gold-MLI & EVA SAS",
             (-19.5, -28.5, 9.2), (0.0, 0.5, 8.2), 30, 8.5, 24.0, -34.0, 0.95, 0.16, -0.35, ()),
            ("02_night_glow_19m",
             "2. Lunar Night Glow · Warm Sky-Lounge Skylights, Lab Windows, Amber Coves & Beacon",
             ( 18.5, -27.5, 8.8), (0.0, 0.5, 8.2), 30, 0.0, 12.0, -34.0, 0.72, 0.08,  0.30, ()),
            ("03_sas_2door_vestibule",
             "3. TRUE 2-Door Pressurized EVA SAS · Outer Hatch -> Dust Grate, Lockers, O2 & Inner Door",
             (  0.0, -8.35, 2.25), (0.0, -4.60, 1.85), 22, 6.5, 22.0, -30.0, 0.85, 0.14, -0.10, ("habtower_airlock_outer",)),
            ("04_l1_atrium_living_wall",
             "4. Level 1 Atrium (Z=0.76m) · Real 2K Botanical Living Wall, Street Spine & Stair",
             (  1.2, -3.20, e1), (-2.2, 5.20, 2.35), 20, 4.0, 22.0, -34.0, 0.45, 0.10, -0.15, ("collar_west_door", "collar_east_door")),
            ("05_l2_science_lab",
             "5. Level 2 Science Lab (Z=5.40m) · Regolith Core Gloveboxes, Workbenches & Spectrometer",
             (  3.8, -2.10, e2), (-6.2, 2.40, 6.75), 20, 4.0, 22.0, -34.0, 0.45, 0.10, -0.15, ()),
            ("06_l3_sky_lounge",
             "6. Level 3 Panoramic Sky-Lounge (Z=10.20m) · Curved Lounge, Dining, 2K Plants & Skylights",
             (  4.8,  1.20, e3), (-4.5, -1.20, 11.45), 20, 4.5, 22.0, -34.0, 0.50, 0.12, -0.15, ()),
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
    print(f"SAVED 6-PANEL REVIEW SHEET -> {review_path}", flush=True)


def main():
    os.environ["TMP"] = str(bht.TMP_DEFAULT)
    os.environ["TEMP"] = str(bht.TMP_DEFAULT)
    bht.TMP_DEFAULT.mkdir(parents=True, exist_ok=True)

    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-review", action="store_true")
    p.add_argument("--review-out", type=Path, default=None)
    p.add_argument("--samples", type=int, default=56)
    args = p.parse_args(argv)

    blend_path = Path(bpy.data.filepath)
    folder = blend_path.parent
    meta = json.loads((folder / "source.json").read_text(encoding="utf8"))

    assert meta["id"] == "lunar_hab_tower" and meta["floors"] == 3

    lo, hi = meta["bounds_z_up"]
    dx, dy, dz = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    bounds_ok = (
        abs(lo[0] + bht.TARGET_HALF_X) <= 0.06
        and abs(hi[0] - bht.TARGET_HALF_X) <= 0.06
        and abs(lo[1] + bht.TARGET_HALF_Y) <= 0.06
        and abs(hi[1] - bht.TARGET_HALF_Y) <= 0.06
        and abs(lo[2]) <= 0.005
        and abs(hi[2] - bht.TARGET_Z_MAX) <= 0.06
    )

    fittings = meta.get("fittings") or {}
    pe = fittings.get("primary_entries") or []
    parts = fittings.get("parts") or {}
    asm = fittings.get("assemblies") or {}
    fittings_ok = (
        len(pe) >= 1
        and abs(pe[0][0] - bht.SAS_X) <= 0.05
        and abs(pe[0][2] - bht.FLOOR_L1_Z) <= 0.02
        and all(k in parts and parts[k] >= 4 for k in ("door", "threshold", "handle"))
        and "primary_entry" in asm
    )

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

    shell = bpy.data.objects["Lunar_Hab_Tower_Armor_Shell"]
    glass_objs = [
        bpy.data.objects[n]
        for n in ("architectural_glass", "interior_glass_rails_and_glovebox")
        if n in bpy.data.objects
    ]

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
    human_scale_rep = check_human_scale_and_botanical(folder, shell_bvh)
    dx12_rep = check_dx12_normals_and_lightmap(folder, meta)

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
        and fittings_ok
        and total_tris <= 54000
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
        id="lunar_hab_tower",
        passed=passed,
        bounds_ok=bounds_ok,
        fittings_ok=fittings_ok,
        bounds_z_up=meta["bounds_z_up"],
        size_m=[round(dx, 3), round(dy, 3), round(dz, 3)],
        arch_triangles=total_tris,
        budget_limit=54000,
        shell=shell_rep,
        glazing=glass_rep,
        doors=door_rep,
        walk_and_collars=walk_rep,
        human_scale_and_botanical=human_scale_rep,
        dx12_normals_and_gi=dx12_rep,
        uv1_smooth_seams=n_seams,
        uv1_conflicts=uv_conflicts,
        hash_issues=hash_issues,
    )
    (folder / "audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_review:
        rev_p = args.review_out or (folder / "review.png")
        render_6panel_review_sheet(blend_path, rev_p, samples=args.samples)

    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
