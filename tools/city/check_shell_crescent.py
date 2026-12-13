"""Comprehensive geometry, 1:1 human-scale, 5-LOD PV, door, collision, walk-clearance,
and Cycles BEFORE/AFTER (exterior 3/4 + crescent wing + interior L1/L2) proof renderer
for `shell_crescent` (Lot C1b — 2-storey crescent courtyard habitat).

Usage (Blender CLI):
  blender -b -t 4 <arch>/maison.blend --python-exit-code 1 -P tools/city/check_shell_crescent.py -- \
    [--render-proofs] [--proof-out <path.png>] [--samples 48]
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_shell_crescent as bsc
import furnished_contacts
import hero_shell_tripo as hst
import review_furnished as rf
import roof_laminate
import surface_contacts

LEGACY_MASTER_DEFAULT = Path(r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/shell_crescent/master.glb")

PRIMARY_FURNITURE = {
    "custom_curved_sofa",
    "custom_dining_table",
    "custom_dining_chair",
    "custom_platform_bed",
    "modern_arm_chair_01",
    "mid_century_lounge_chair",
    "coffee_table_round_01",
    "modern_coffee_table_01",
    "wooden_display_shelves_01",
    "modern_wooden_cabinet",
    "custom_terrace_set",
    "outdoor_bistro_set",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mesh_tris_world(obj):
    m = obj.data
    m.calc_loop_triangles()
    M = np.asarray(obj.matrix_world)
    v = np.empty((len(m.vertices), 3), dtype="f4")
    m.vertices.foreach_get("co", v.ravel())
    v = v @ M[:3, :3].T + M[:3, 3]
    f = np.empty((len(m.loop_triangles), 3), dtype="i4")
    m.loop_triangles.foreach_get("vertices", f.ravel())
    return v[f]


def check_shell(shell_obj):
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.verts.ensure_lookup_table()
    visited = set()
    comps = 0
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
    tris = len(shell_obj.data.loop_triangles)
    return dict(
        triangles=tris, components=comps,
        nonmanifold_edges=nonmanifold, boundary_edges=boundary,
        passed=(comps == 1 and nonmanifold == 0 and boundary == 0),
    )


def check_glazing_planarity(glass_obj):
    mesh = glass_obj.data
    max_warp_mm = 0.0
    quads = 0
    for poly in mesh.polygons:
        if len(poly.vertices) == 4:
            quads += 1
            pts = [mesh.vertices[vi].co for vi in poly.vertices]
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length > 1e-8:
                n.normalize()
                warp = abs((pts[3] - pts[0]).dot(n)) * 1000.0
                max_warp_mm = max(max_warp_mm, warp)
    return dict(quads=quads, max_warp_mm=round(max_warp_mm, 4), passed=(max_warp_mm <= 0.5))


def check_louvers(louver_obj, shell_obj):
    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell_obj, deps)
    bm = bmesh.new()
    bm.from_mesh(louver_obj.data)
    bm.verts.ensure_lookup_table()
    visited = set()
    blades = []
    for v in bm.verts:
        if v.index in visited:
            continue
        stack, comp = [v], []
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            comp.append(cur.co.copy())
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    stack.append(ov)
        blades.append(np.array([[p.x, p.y, p.z] for p in comp]))
    bm.free()

    issues = []
    for i, pts in enumerate(blades):
        cx, cy = float(pts[:, 0].mean()), float(pts[:, 1].mean())
        z_lo, z_hi = float(pts[:, 2].min()), float(pts[:, 2].max())
        top_out = shell_bvh.ray_cast(Vector((cx, cy, 9.5)), Vector((0.0, 0.0, -1.0)), 9.5)[0]
        if top_out is not None and z_hi >= top_out.z - 0.06:
            issues.append(f"blade {i} ({cx:.2f},{cy:.2f}) pokes near outer roof ({z_hi:.3f} vs {top_out.z:.3f})")
    return dict(blades=len(blades), issues=issues, passed=(len(blades) >= 12 and not issues))


def check_pv_5_lods(shell_obj, laminate_spec):
    ratios = [1.0, 0.55, 0.28, 0.14, 0.07]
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
        for field in laminate_spec["fields"]:
            _, _, _, rep = roof_laminate.construct(field, level, tree, roof)
            field_reps.append(rep)
        bpy.data.objects.remove(dup, do_unlink=True)
        lod_results.append(dict(
            lod=level,
            min_clearance_mm=round(min(r["clearance_guaranteed_m"] for r in field_reps) * 1000.0, 2),
            max_correction_mm=round(max(r["correction_m"] for r in field_reps) * 1000.0, 2),
            total_pv_tris=sum(r["triangles"] for r in field_reps),
        ))
    return lod_results


def check_doors(folder: Path):
    doors_p = folder / "doors.json"
    if not doors_p.is_file():
        return dict(passed=False, error="Missing doors.json")
    doc = json.loads(doors_p.read_text(encoding="utf8"))
    doors = doc.get("doors", [])
    issues = []
    for d in doors:
        glb = Path(d["glb"])
        if not glb.is_file():
            issues.append(f"{d['id']}: missing GLB {glb}")
        elif sha256_file(glb) != d.get("glb_sha256"):
            issues.append(f"{d['id']}: GLB sha256 mismatch")
        zr = d.get("z_range", [0, 0])
        dh = zr[1] - zr[0]
        if not (2.15 <= dh <= 2.45):
            issues.append(f"{d['id']}: door height {dh:.3f} m outside [2.15, 2.45]")
    return dict(count=len(doors), ids=[d["id"] for d in doors], issues=issues, passed=(len(doors) >= 3 and not issues))


def check_walk_spec_and_collision(folder: Path):
    col_p = folder / "collision.json"
    spec_p = folder / "walk_spec.json"
    if not col_p.is_file() or not spec_p.is_file():
        return dict(passed=False, error="Missing collision.json or walk_spec.json")
    col = json.loads(col_p.read_text(encoding="utf8"))
    spec = json.loads(spec_p.read_text(encoding="utf8"))
    walk_tris = col.get("walk_triangles", [])
    wall_tris = col.get("wall_triangles", [])
    if not walk_tris or not wall_tris:
        return dict(passed=False, error="Empty walk_triangles or wall_triangles")

    def make_bvh(tris):
        v, f = [], []
        for t in tris:
            b = len(v)
            v.extend(t)
            f.append((b, b + 1, b + 2))
        return BVHTree.FromPolygons(v, f, all_triangles=True)

    wall_bvh = make_bvh(wall_tris)
    walk_bvh = make_bvh(walk_tris)

    min_clear = 999.0
    worst_pt = None
    missing_floor = []
    for rt in spec.get("routes", []):
        pts = rt["points"]
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            steps = max(2, int(math.ceil((vb - va).length / 0.18)))
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                # Floor support check
                fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.55)), Vector((0, 0, -1)), 1.25)[0]
                if fh is None or abs(fh.z - p.z) > 0.22:
                    missing_floor.append([rt["name"], round(p.x, 2), round(p.y, 2), round(p.z, 2),
                                          None if fh is None else round(fh.z, 3)])
                # Horizontal wall clearance in walker body band [z+0.35, z+1.68]
                for dz in (0.45, 0.95, 1.45):
                    probe = Vector((p.x, p.y, p.z + dz))
                    hit = wall_bvh.find_nearest(probe, 2.0)[0]
                    if hit is not None and abs(hit.z - probe.z) < 0.25:
                        d_xy = math.hypot(hit.x - p.x, hit.y - p.y)
                        if d_xy < min_clear:
                            min_clear = d_xy
                            worst_pt = [rt["name"], round(p.x, 3), round(p.y, 3), round(p.z, 3)]

    barriers_ok = 0
    failed_barriers = []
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
        walk_triangles=len(walk_tris),
        wall_triangles=len(wall_tris),
        min_wall_clearance_m=round(min_clear, 3),
        worst_point=worst_pt,
        missing_floor_samples=missing_floor[:8],
        missing_floor_count=len(missing_floor),
        barriers_blocked=barriers_ok,
        barriers_total=len(spec.get("barriers", [])),
        failed_barriers=failed_barriers,
        passed=(min_clear >= 0.34 and not missing_floor and not failed_barriers),
    )


def check_human_scale_and_props(folder: Path, shell_bvh: BVHTree):
    deps = bpy.context.evaluated_depsgraph_get()
    sof = bpy.data.objects.get("l2_slab_soffit_oak")
    sof_bvh = BVHTree.FromObject(sof, deps) if sof else None
    sky_g = bpy.data.objects.get("oculus_skylight_glass")
    sky_bvh = BVHTree.FromObject(sky_g, deps) if sky_g else None

    # 1. Habitable ceiling heights across L1 wings, L1 rear living, central atrium, and L2 mezzanine
    probes = [
        ("l1_dining",   -8.20, -1.10, bsc.FLOOR_L1_Z),
        ("l1_kitchen",  -6.00,  1.40, bsc.FLOOR_L1_Z),
        ("l1_atrium",    1.00, -1.20, bsc.FLOOR_L1_Z),
        ("l1_living",    1.20,  3.20, bsc.FLOOR_L1_Z),
        ("l1_bedroom",   9.10, -3.00, bsc.FLOOR_L1_Z),
        ("l2_mezz_c",    1.00,  3.20, bsc.FLOOR_L2_Z),
        ("l2_mezz_r",    3.50,  3.00, bsc.FLOOR_L2_Z),
        ("l2_study_l",  -3.50,  3.50, bsc.FLOOR_L2_Z),
    ]
    ceil_rep = {}
    for lbl, x, y, flz in probes:
        hs = [shell_bvh.ray_cast(Vector((x, y, flz + 1.4)), Vector((0, 0, 1)), 7.5)[0]]
        if sof_bvh and flz < bsc.FLOOR_L2_Z - 1.0:
            hs.append(sof_bvh.ray_cast(Vector((x, y, flz + 1.4)), Vector((0, 0, 1)), 5.0)[0])
        if sky_bvh:
            hs.append(sky_bvh.ray_cast(Vector((x, y, flz + 1.4)), Vector((0, 0, 1)), 8.0)[0])
        zs = [h.z for h in hs if h is not None and h.z > flz + 1.5]
        eff = min(zs) if zs else None
        ceil_rep[lbl] = round(eff - flz, 3) if eff is not None else None

    ceil_ok = all(v is not None and v >= 2.70 for v in ceil_rep.values())

    # 2. Props, primary furniture scale >= 0.94, pendant clearance >= 2.35 m, and zero wall/glass clips
    props_p = folder / "props.json"
    if not props_p.is_file():
        return dict(ceilings=ceil_rep, ceilings_ok=ceil_ok, props_checked=False, passed=ceil_ok)

    placements = json.loads(props_p.read_text(encoding="utf8")).get("placements", [])
    prim_bad = []
    pendant_rep = []
    pendant_bad = []
    for idx, pl in enumerate(placements):
        pid, sc = pl["prop"], float(pl.get("scale", 1.0))
        if pid in PRIMARY_FURNITURE and sc < 0.94:
            prim_bad.append((idx, pid, sc))
        if pid == "modern_ceiling_lamp_01":
            px, py, pz = pl["pos"]
            # Raycast straight down onto actual interior floor meshes (L1 & L2) just like check_batch_walk.py!
            fl_hits = []
            for fname in ("interior_l1_floor", "interior_l2_floor", "crescent_forecourt_plaza"):
                fo = bpy.data.objects.get(fname)
                if fo:
                    fb = BVHTree.FromObject(fo, deps)
                    fh = fb.ray_cast(Vector((px, py, pz - 0.8)), Vector((0, 0, -1)), 8.0)[0]
                    if fh is not None:
                        fl_hits.append(fh.z)
            flz = max(fl_hits) if fl_hits else bsc.FLOOR_L1_Z
            bot = pz - 0.9515515 * sc
            clr = bot - flz
            top_out = shell_bvh.ray_cast(Vector((px, py, 9.8)), Vector((0, 0, -1)), 9.8)[0]
            roof_m = (top_out.z - pz) if top_out else 9.9
            rec = dict(idx=idx, pos=[round(px, 2), round(py, 2), round(pz, 3)], floor_z=round(flz, 3),
                       clear_m=round(clr, 3), roof_margin_m=round(roof_m, 3))
            pendant_rep.append(rec)
            if clr < 2.35 or roof_m < 0.05:
                pendant_bad.append(rec)

    # Check UV1 zero overlapping texels on opaque arch meshes
    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    uv_conflicts = 0
    if any(o.data.uv_layers.get("UVLightmap") for o in arch_objs):
        uv_conflicts = furnished_contacts.receivers(arch_objs, 1024)[3]

    # Check bounds footprint drift vs legacy (29.338 x 18.539 m, within +-6%) and height in [7.60, 8.10]
    pts = np.vstack([mesh_tris_world(o).reshape(-1, 3) for o in arch_objs if o.name != "foundation_plinth"])
    lo, hi = pts.min(0), pts.max(0)
    w, d, h = float(hi[0] - lo[0]), float(hi[1] - lo[1]), float(hi[2] - lo[2])
    drift_x = abs(w - 29.338) / 29.338 * 100.0
    drift_y = abs(d - 18.539) / 18.539 * 100.0
    bounds_ok = (drift_x <= 6.0 and drift_y <= 6.0 and 7.60 <= h <= 8.10)

    return dict(
        ceilings_m=ceil_rep,
        ceilings_ok=ceil_ok,
        prop_count=len(placements),
        primary_scale_failures=prim_bad,
        pendants=pendant_rep,
        pendant_failures=pendant_bad,
        uv1_conflicts=uv_conflicts,
        above_ground_size_m=[round(w, 3), round(d, 3), round(h, 3)],
        footprint_drift_pct=[round(drift_x, 2), round(drift_y, 2)],
        bounds_ok=bounds_ok,
        passed=(ceil_ok and not prim_bad and not pendant_bad and uv_conflicts == 0 and bounds_ok),
    )


# ---------------------------------------------------------------------------
# Cycles BEFORE vs AFTER (Exterior 3/4 + Crescent Wing + Interior L1/L2) Proofs
# ---------------------------------------------------------------------------
def setup_cycles_accents():
    """Attach procedural PV cells and clean Cycles architectural glass & warm interior lights."""
    solar = bpy.data.materials.get("solar")
    if solar and solar.node_tree:
        nt = solar.node_tree
        bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bs:
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = rf.pv_cells()
            nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
            bs.inputs["Metallic"].default_value = 0.35
            bs.inputs["Roughness"].default_value = 0.20
            bs.inputs["Coat Weight"].default_value = 0.28
            bs.inputs["Coat Roughness"].default_value = 0.12

    glass = bpy.data.materials.get("arch_glass")
    if glass and glass.node_tree:
        bs = next((n for n in glass.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bs:
            bs.inputs["Base Color"].default_value = (0.88, 0.96, 0.96, 1.0)
            bs.inputs["Transmission Weight"].default_value = 0.92
            bs.inputs["Alpha"].default_value = 0.24
            bs.inputs["Roughness"].default_value = 0.032

    # Temporarily import interactive door leaves in closed/partially-open hero pose for Cycles beauty proof!
    blend_dir = Path(bpy.data.filepath).parent
    doors_p = blend_dir / "doors.json"
    if doors_p.is_file():
        ddoc = json.loads(doors_p.read_text(encoding="utf8"))
        for d in ddoc.get("doors", []):
            glb = Path(d["glb"])
            if not glb.is_file():
                continue
            before = set(bpy.context.scene.objects)
            bpy.ops.import_scene.gltf(filepath=str(glb))
            for o in [obj for obj in bpy.context.scene.objects if obj not in before and obj.type == "MESH"]:
                piv = Vector(d["pivot"])
                yaw = math.radians(float(d["closed_yaw_deg"]))
                # Slightly ajar main_entry (12 deg) or closed for crisp exterior read
                o.matrix_world = Matrix.Translation(piv) @ Matrix.Rotation(yaw, 4, "Z") @ o.matrix_world
                # Rebind matching materials from scene so door renders with full 2K PBR!
                for slot in o.material_slots:
                    if slot.material:
                        base = slot.material.name.split(".")[0]
                        if base in bpy.data.materials:
                            slot.material = bpy.data.materials[base]


def render_proof_sheet(arch_dir: Path, proof_out: Path, legacy_glb: Path, samples: int = 48):
    """Render 9-panel (3x3) Cycles BEFORE vs AFTER proof contact sheet:
      Row 1: [BEFORE Legacy 3/4]      [AFTER Hero Front]             [AFTER 3/4 Crescent + Twin PV]
      Row 2: [AFTER Dusk Hero]        [AFTER Rear + L2 Sky-Loggia]   [AFTER Crescent Forecourt & Doors]
      Row 3: [L1 Atrium/Living 1.68m] [L1 Dining / Master Suite]     [L2 Mezzanine & Stair 1.68m]
    """
    tmp_dir = arch_dir / "_proof_frames"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    res_x, res_y = 768, 480

    # --- Panel 0: BEFORE Legacy Master (isolated temp scene!) ---
    before_path = tmp_dir / "00_before_legacy.png"
    with bsc.gpu_lock("c1-crescent:proof"):
        # First render BEFORE in a clean temporary scene so AFTER scene stays untouched
        orig_scene = bpy.context.scene
        b_scene = bpy.data.scenes.new("_LegacyBefore")
        bpy.context.window.scene = b_scene
        bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
        # Ground plane
        bpy.ops.mesh.primitive_plane_add(size=120.0, location=(0, 0, -0.02))
        g_obj = bpy.context.active_object
        gmat = bpy.data.materials.new("_BeforeGround")
        gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.20, 0.27, 0.14, 1.0)
        gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.94
        g_obj.data.materials.append(gmat)

        w_b = bpy.data.worlds.new("_BeforeWorld")
        b_scene.world = w_b
        nt = w_b.node_tree
        nt.nodes.clear()
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "MULTIPLE_SCATTERING"
        sky.sun_elevation = math.radians(28.0)
        sky.sun_rotation = math.radians(-140.0)
        bg = nt.nodes.new("ShaderNodeBackground")
        bg.inputs["Strength"].default_value = 0.35
        out_w = nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

        cam_d = bpy.data.cameras.new("_BCam")
        cam_o = bpy.data.objects.new("_BCam", cam_d)
        b_scene.collection.objects.link(cam_o)
        b_scene.camera = cam_o
        cam_o.location = Vector((-16.5, -24.5, 6.2))
        cam_o.rotation_euler = (Vector((0.0, -0.5, 3.3)) - cam_o.location).to_track_quat("-Z", "Y").to_euler()
        cam_d.lens = 32.0

        b_scene.render.engine = "CYCLES"
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == "OPTIX")
        b_scene.cycles.device = "GPU"
        b_scene.cycles.samples = max(24, samples // 2)
        b_scene.cycles.use_denoising = True
        b_scene.render.resolution_x = res_x
        b_scene.render.resolution_y = res_y
        b_scene.view_settings.view_transform = "AgX"
        b_scene.view_settings.exposure = -0.35
        b_scene.render.filepath = str(before_path)
        bpy.ops.render.render(write_still=True)

        # Switch back to AFTER furnished maison.blend scene & remove temp before scene!
        bpy.context.window.scene = orig_scene
        bpy.data.scenes.remove(b_scene)

        # --- Panels 1..7: AFTER AAA Furnished shell_crescent ---
        scene = bpy.context.scene
        setup_cycles_accents()

        # Subtle meadow ground plane around house (keeping Z=-0.015 cleanly below Step 0)
        bpy.ops.mesh.primitive_plane_add(size=140.0, location=(0, 0, -0.015))
        gr = bpy.context.active_object
        grm = bpy.data.materials.new("_AfterGround")
        grm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.24, 0.11, 1.0)
        grm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.94
        gr.data.materials.append(grm)

        # Warm interior architectural lighting (invisible to camera/glass reflection so ZERO white light orbs!)
        for lname, loc, energy, rad in [
            ("_RL_AtriumHi",  ( 1.00, -1.35, 5.25), 480, 0.75),
            ("_RL_AtriumLo",  ( 1.00, -0.80, 2.85), 260, 0.65),
            ("_RL_Living",    ( 1.15,  3.20, 2.90), 290, 0.70),
            ("_RL_Dining",    (-8.20, -1.10, 3.25), 360, 0.65),
            ("_RL_Kitchen",   (-6.00,  1.40, 2.80), 210, 0.50),
            ("_RL_Bedroom",   ( 9.05, -2.95, 3.55), 360, 0.65),
            ("_RL_L2Mezz",    ( 1.20,  3.10, 6.20), 300, 0.70),
            ("_RL_L2Study",   (-3.60,  3.50, 6.00), 200, 0.55),
        ]:
            ld = bpy.data.lights.new(lname, "POINT")
            ld.energy = energy
            ld.color = (1.0, 0.73, 0.42)
            ld.shadow_soft_size = rad
            lo = bpy.data.objects.new(lname, ld)
            lo.location = loc
            lo.visible_camera = False
            lo.visible_glossy = False
            lo.visible_transmission = False
            scene.collection.objects.link(lo)

        world = bpy.data.worlds.new("_AfterWorld")
        scene.world = world
        nt = world.node_tree
        nt.nodes.clear()
        sky = nt.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "MULTIPLE_SCATTERING"
        sky.sun_elevation = math.radians(28.0)
        sky.sun_rotation = math.radians(-142.0)
        bg = nt.nodes.new("ShaderNodeBackground")
        bg.inputs["Strength"].default_value = 0.36
        out_w = nt.nodes.new("ShaderNodeOutputWorld")
        nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

        cam_d = bpy.data.cameras.new("_ACam")
        cam_o = bpy.data.objects.new("_ACam", cam_d)
        scene.collection.objects.link(cam_o)
        scene.camera = cam_o

        scene.render.engine = "CYCLES"
        scene.cycles.device = "GPU"
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 8
        scene.cycles.transparent_max_bounces = 8
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y
        scene.view_settings.view_transform = "AgX"

        eye1 = bsc.FLOOR_L1_Z + 1.68  # Exact 1:1 Exolune Walker::Eye on L1 (2.00 m)!
        eye2 = bsc.FLOOR_L2_Z + 1.68  # Exact 1:1 Exolune Walker::Eye on L2 (5.60 m)!
        shots = [
            ("01_after_hero_front",  ( 0.20, -29.5, 4.2),   ( 0.0,  0.0, 3.6), 38.0, 28.0, 0.34, -0.45),
            ("02_after_34_pv",       (-16.5, -24.5, 9.2),   ( 0.0, -0.5, 3.4), 32.0, 28.0, 0.34, -0.45),
            ("03_after_dusk_hero",   ( 11.5, -26.5, 5.2),   ( 0.0, -0.5, 3.5), 34.0,  4.0, 0.06,  0.05),
            ("04_after_rear_loggia", (  4.5,  24.5, 8.2),   ( 0.5,  2.5, 3.9), 32.0, 24.0, 0.34, -0.45),
            ("05_after_forecourt",   ( -2.8, -11.5, 2.3),   ( 1.2, -3.5, 2.6), 26.0, 26.0, 0.34, -0.42),
            ("06_int_l1_atrium",     (  0.90, -3.50, eye1), (-0.4,  2.8, eye1 + 0.55), 20.0, 26.0, 0.34, -0.38),
            ("07_int_l1_dining",     ( -4.30, -1.50, eye1), (-8.8, -0.8, eye1 - 0.12), 22.0, 26.0, 0.34, -0.38),
            ("08_int_l1_bedroom",    (  5.70, -3.90, eye1), ( 9.5, -2.5, eye1 - 0.15), 22.0, 26.0, 0.34, -0.38),
            ("09_int_l2_mezzanine",  ( -1.60,  2.40, eye2), ( 2.2,  3.2, eye2 - 0.20), 21.0, 26.0, 0.34, -0.38),
        ]

        frame_paths = [before_path]
        for sname, pos, tgt, lens, elev_deg, bg_str, exp_v in shots:
            sky.sun_elevation = math.radians(elev_deg)
            bg.inputs["Strength"].default_value = bg_str
            scene.view_settings.exposure = exp_v
            cam_o.location = Vector(pos)
            cam_o.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
            cam_d.lens = lens
            fp = tmp_dir / f"{sname}.png"
            scene.render.filepath = str(fp)
            bpy.ops.render.render(write_still=True)
            frame_paths.append(fp)

    # Assemble crisp 5x2 (10-panel!) BEFORE vs AFTER exterior + courtyard + ALL L1/L2 interiors contact sheet!
    tiles = []
    for fp in frame_paths:
        img = bpy.data.images.load(str(fp), check_existing=False)
        arr = np.empty(res_x * res_y * 4, dtype=np.float32)
        img.pixels.foreach_get(arr)
        rgba = np.rint(np.clip(np.flipud(arr.reshape(res_y, res_x, 4)), 0.0, 1.0) * 255.0).astype(np.uint8)
        tiles.append(rgba)
        bpy.data.images.remove(img)

    row0 = np.hstack(tiles[:5])
    row1 = np.hstack(tiles[5:10])
    sheet = np.vstack([row0, row1])
    proof_out.parent.mkdir(parents=True, exist_ok=True)
    hst.write_png(proof_out, sheet)
    print(f"WROTE CYCLES PROOF CONTACT SHEET: {proof_out}", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-proofs", action="store_true")
    p.add_argument("--proof-out", type=Path, default=None)
    p.add_argument("--legacy-glb", type=Path, default=LEGACY_MASTER_DEFAULT)
    p.add_argument("--samples", type=int, default=48)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

    folder = Path(bpy.data.filepath).resolve().parent
    meta = json.loads((folder / "source.json").read_text(encoding="utf8"))

    shell = bpy.data.objects["Tripo_Carved_Shell"]
    glass = bpy.data.objects["architectural_glass"]
    louvers = bpy.data.objects["cedar_louvers"]
    deps = bpy.context.evaluated_depsgraph_get()
    shell_bvh = BVHTree.FromObject(shell, deps)

    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]
    total_arch_tris = 0
    for o in arch_objs:
        o.data.calc_loop_triangles()
        total_arch_tris += len(o.data.loop_triangles)

    rep_shell = check_shell(shell)
    rep_glass = check_glazing_planarity(glass)
    rep_louvers = check_louvers(louvers, shell)
    rep_pv = check_pv_5_lods(shell, meta["roof_laminate"])
    rep_doors = check_doors(folder)
    rep_walk = check_walk_spec_and_collision(folder)
    rep_scale = check_human_scale_and_props(folder, shell_bvh)

    pv_ok = all(r["min_clearance_mm"] >= 13.0 for r in rep_pv) and len(rep_pv) == 5
    all_ok = (
        total_arch_tris <= 59900
        and rep_shell["passed"]
        and rep_glass["passed"]
        and rep_louvers["passed"]
        and pv_ok
        and rep_doors["passed"]
        and rep_walk["passed"]
        and rep_scale["passed"]
    )
    report = dict(
        id="shell_crescent",
        passed=all_ok,
        total_arch_tris=total_arch_tris,
        shell=rep_shell,
        glazing=rep_glass,
        louvers=rep_louvers,
        pv_5_lods=rep_pv,
        pv_ok=pv_ok,
        doors=rep_doors,
        walk=rep_walk,
        human_scale=rep_scale,
    )
    out_json = folder / "audit_shell_crescent.json"
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(json.dumps(report, indent=2), flush=True)

    if args.render_proofs:
        proof_p = args.proof_out or (folder / "shell_crescent_proof_sheet.png")
        render_proof_sheet(folder, proof_p, args.legacy_glb, samples=args.samples)

    if not all_ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
