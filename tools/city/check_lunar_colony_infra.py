"""Independent AAA geometry, DX12 outward-normal, manifold, UV1 lightmap, collision,
planar arch_glass, drive-through clearance, 5-LOD cook.py, and SHA-256 provenance auditor
for the Lunar Colony Vertical & Ground Operations Infrastructure Pack:

  1. lunar_reactor      (14.5 x 14.5 x 15.0 m, lo[2]=0.000, <= 22,000 tris LOD0)
  2. lunar_cargo_gantry (18.0 x 12.0 x 15.5 m, lo[2]=0.000, <= 22,000 tris LOD0, aisle >= 6.5 m)
  3. lunar_rover        ( 6.8 x  3.2 x  3.0 m, lo[2]=0.000, <= 16,000 tris LOD0, arch_glass 0.0 mm warp)

Usage:
  python tools/city/check_lunar_colony_infra.py
  blender -b --factory-startup --python-exit-code 1 -P tools/city/check_lunar_colony_infra.py --
  blender -b --factory-startup --python-exit-code 1 -P tools/city/check_lunar_colony_infra.py -- --geometry-only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_OUT = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\models")
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
DEFAULT_TMP = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\tmp")
EXPECTED_SCANS_ROOT = Path(r"G:\ExoluneAssets\arch-scans")

VALID_CITY_ROLES = {
    "ceramic", "teal", "timber", "solar", "glazing", "bronze", "light", "stone",
    "leaf", "soil", "flower", "water", "room_glass", "cabin_glass", "door_glass",
    "rubber", "satin_metal", "control_screen", "service_panel", "control_panel",
    "slatted_timber", "arch_glass", "arch_water", "linen", "prop_pbr",
}

# Exact production cook.py LOD ratios from assets/city/solarpunk.json
COOK_LOD_RATIOS = [1.0, 0.6, 0.3, 0.12, 0.045]

ASSET_GATES = {
    "lunar_reactor": {
        "target_size": (14.5, 14.5, 15.0),
        "tol_xy": 0.30,
        "tol_z": 0.15,
        "tri_max": 22000,
        "tri_min": 6000,
        "require_glass": False,
        "required_roles": {"bronze", "satin_metal", "ceramic", "stone", "light", "control_screen"},
        "probe_mode": "cardinal",
        "probe_r": 9.0,
    },
    "lunar_cargo_gantry": {
        "target_size": (18.0, 12.0, 15.5),
        "tol_xy": 0.30,
        "tol_z": 0.15,
        "tri_max": 22000,
        "tri_min": 6000,
        "require_glass": False,
        "required_roles": {"bronze", "satin_metal", "ceramic", "stone", "light", "control_screen"},
        "probe_mode": "gantry_bays",
        "probe_r": 11.0,
    },
    "lunar_rover": {
        "target_size": (6.8, 3.2, 3.0),
        "tol_xy": 0.20,
        "tol_z": 0.10,
        "tri_max": 16000,
        "tri_min": 5000,
        "require_glass": True,
        "required_roles": {"bronze", "satin_metal", "ceramic", "rubber", "linen", "arch_glass", "light", "control_screen"},
        "probe_mode": "cardinal",
        "probe_r": 5.5,
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_lf_only(paths: list[Path], failures: list[str]):
    for p in paths:
        if not p.is_file():
            failures.append(f"Missing script for LF check: {p}")
            continue
        raw = p.read_bytes()
        if b"\r" in raw:
            failures.append(f"CR byte detected (must be LF-only, 0 CR bytes): {p}")


def audit_collision(asset_id: str, col_path: Path, gate: dict, failures: list[str]) -> dict:
    import numpy as np
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    col = json.loads(col_path.read_text(encoding="utf8"))
    walls = col.get("wall_triangles") or []
    wall_arr = np.asarray(walls, dtype=np.float64)
    if wall_arr.ndim != 3 or wall_arr.shape[1:] != (3, 3) or len(wall_arr) < 8:
        failures.append(f"{asset_id}: collision.json invalid or too few wall_triangles ({len(walls)})")
        return {"wall_triangles": len(walls), "blocked_rays": 0, "total_rays": 8}

    if len(wall_arr) >= 65536:
        failures.append(f"{asset_id}: collision.json wall_triangles exceeds engine limit 65536")
    if not np.isfinite(wall_arr).all():
        failures.append(f"{asset_id}: collision.json contains non-finite coordinates")

    w_cross = np.cross(wall_arr[:, 1] - wall_arr[:, 0], wall_arr[:, 2] - wall_arr[:, 0])
    w_areas = 0.5 * np.linalg.norm(w_cross, axis=1)
    w_degen = int((w_areas < 1e-5).sum())
    if w_degen > 0:
        failures.append(f"{asset_id}: collision.json has {w_degen} degenerate wall triangles")

    w_zmin = float(wall_arr[:, :, 2].min())
    w_zmax = float(wall_arr[:, :, 2].max())
    if w_zmin > 0.05 or w_zmax < 1.80:
        failures.append(f"{asset_id}: collision wall Z range [{w_zmin:.2f}, {w_zmax:.2f}] fails player block [0, 1.8]")

    verts = []
    polys = []
    for tri in walls:
        base = len(verts)
        for pt in tri:
            verts.append(Vector(pt))
        polys.append((base, base + 1, base + 2))
    tree = BVHTree.FromPolygons(verts, polys, all_triangles=True)

    hits = 0
    total_rays = 0
    aisle_clear = True

    if gate["probe_mode"] == "cardinal":
        pr = gate["probe_r"]
        for z_h in (0.90, 1.50):
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                total_rays += 1
                origin = Vector((dx * pr, dy * pr, z_h))
                direction = Vector((-dx, -dy, 0.0))
                loc, _n, _idx, dist = tree.ray_cast(origin, direction, pr + 0.5)
                if loc is not None and dist < pr - 0.10:
                    hits += 1
                else:
                    failures.append(
                        f"{asset_id}: collision ray from ({origin.x:.1f},{origin.y:.1f},{z_h:.1f}) NOT blocked"
                    )
    else:
        # Gantry: 8/8 blocked across West & East leg/cargo staging bays + verify central 7.2 m drive-through aisle CLEAR!
        probes = [
            (Vector((-11.0,  0.0, 0.90)), Vector(( 1,  0, 0)), 8.0),
            (Vector((-11.0,  0.0, 1.50)), Vector(( 1,  0, 0)), 8.0),
            (Vector(( 11.0,  0.0, 0.90)), Vector((-1,  0, 0)), 8.0),
            (Vector(( 11.0,  0.0, 1.50)), Vector((-1,  0, 0)), 8.0),
            (Vector((-6.0,  -8.0, 0.90)), Vector(( 0,  1, 0)), 8.0),
            (Vector((-6.0,   8.0, 1.50)), Vector(( 0, -1, 0)), 8.0),
            (Vector(( 6.0,  -8.0, 0.90)), Vector(( 0,  1, 0)), 8.0),
            (Vector(( 6.0,   8.0, 1.50)), Vector(( 0, -1, 0)), 8.0),
        ]
        for origin, direction, max_d in probes:
            total_rays += 1
            loc, _n, _idx, dist = tree.ray_cast(origin, direction, max_d)
            if loc is not None and dist < max_d - 0.10:
                hits += 1
            else:
                failures.append(
                    f"{asset_id}: gantry flank ray from ({origin.x:.1f},{origin.y:.1f},{origin.z:.1f}) NOT blocked"
                )
        # Verify central >= 6.5 m drive-through rover corridor is 100% passable in collision.json
        for ax in (-3.25, 0.0, 3.25):
            for az in (0.90, 1.50):
                loc, _n, _idx, _d = tree.ray_cast(Vector((ax, -7.5, az)), Vector((0, 1, 0)), 15.0)
                if loc is not None:
                    aisle_clear = False
                    failures.append(f"{asset_id}: rover drive-through aisle blocked at X={ax:.2f}, Z={az:.2f} -> {loc}")

    return {
        "wall_triangles": len(walls),
        "blocked_rays": hits,
        "total_rays": total_rays,
        "aisle_clear": aisle_clear,
    }


def _check_outward_components(bm, o_name: str, is_glass: bool, failures: list[str]) -> tuple[int, int]:
    """Verify 100% of closed solid connected components have positive signed volume (DX12 outward normals!)."""
    if is_glass:
        return 0, 0
    bm.faces.ensure_lookup_table()
    visited = set()
    total_comps = 0
    inverted_comps = 0
    for seed in bm.faces:
        if seed.index in visited:
            continue
        comp = []
        stack = [seed]
        visited.add(seed.index)
        while stack:
            f = stack.pop()
            comp.append(f)
            for e in f.edges:
                for nf in e.link_faces:
                    if nf.index not in visited:
                        visited.add(nf.index)
                        stack.append(nf)
        total_comps += 1
        vol6 = 0.0
        for f in comp:
            vs = [v.co for v in f.verts]
            v0 = vs[0]
            for k in range(1, len(vs) - 1):
                vol6 += v0.dot(vs[k].cross(vs[k + 1]))
        if vol6 <= 0.0:
            inverted_comps += 1
    if inverted_comps > 0:
        failures.append(
            f"DX12 outward-normal failure on {o_name}: {inverted_comps}/{total_comps} closed components have inward/negative volume!"
        )
    return total_comps, inverted_comps


def audit_asset(asset_id: str, out_root: Path, geometry_only: bool = False) -> dict:
    import bmesh
    import bpy
    import numpy as np
    from mathutils import Vector

    here = Path(__file__).resolve().parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    import cook
    from furnished_contacts import receivers

    gate = ASSET_GATES[asset_id]
    asset_dir = out_root / asset_id
    failures: list[str] = []
    checks: dict = {}

    src_path = asset_dir / "source.json"
    glb_path = asset_dir / "master.glb"
    blend_path = asset_dir / "master.blend"
    lm_path = asset_dir / "lightmap.png"
    col_path = asset_dir / "collision.json"

    for req in (src_path, glb_path, blend_path, lm_path, col_path):
        if not req.is_file():
            failures.append(f"{asset_id}: missing deliverable {req.name}")
    if failures:
        return {"id": asset_id, "passed": False, "failures": failures, "checks": checks}

    # 1. Verify source.json contract & exact SHA-256 hashes
    src = json.loads(src_path.read_text(encoding="utf8"))
    if src.get("id") != asset_id:
        failures.append(f"{asset_id}: source.json id={src.get('id')!r}")
    if src.get("floors") != 1:
        failures.append(f"{asset_id}: source.json floors={src.get('floors')!r} != 1")
    if src.get("aaa_exterior") is not True:
        failures.append(f"{asset_id}: source.json aaa_exterior != True")
    if src.get("neural_mesh") is not False:
        failures.append(f"{asset_id}: source.json neural_mesh != False")

    for key, fpath in (
        ("master_sha256", glb_path),
        ("blend_sha256", blend_path),
        ("lightmap_sha256", lm_path),
        ("collision_sha256", col_path),
    ):
        actual = sha256_file(fpath)
        if src.get(key) != actual:
            failures.append(f"{asset_id}: {key} mismatch ({src.get(key)} != {actual})")

    lm_spp = int(src.get("lightmap_samples", 0))
    if not (96 <= lm_spp <= 128):
        failures.append(f"{asset_id}: lightmap_samples={lm_spp} outside [96, 128]")

    scans_dir = Path(src.get("scans_dir", ""))
    if scans_dir.resolve() != EXPECTED_SCANS_ROOT.resolve() or not scans_dir.is_dir():
        failures.append(f"{asset_id}: scans_dir must be {EXPECTED_SCANS_ROOT}, got {scans_dir}")

    for fname, fsha in (src.get("tools") or {}).items():
        tp = here / fname
        if not tp.is_file():
            failures.append(f"{asset_id}: recorded tool missing: {tp}")
        elif sha256_file(tp) != fsha:
            failures.append(f"{asset_id}: tool hash mismatch for {fname}")

    profiles = src.get("material_profiles") or {}
    used_roles = set()
    for mname, prof in profiles.items():
        role = prof.get("city_material", "")
        used_roles.add(role)
        if role not in VALID_CITY_ROLES:
            failures.append(f"{asset_id}: material {mname} has invalid city_material={role!r}")
        scan = prof.get("scan", "")
        if scan and not (scans_dir / scan).is_dir():
            failures.append(f"{asset_id}: material {mname} scan folder missing: {scans_dir / scan}")
    missing_roles = sorted(gate["required_roles"] - used_roles)
    if missing_roles:
        failures.append(f"{asset_id}: missing expected city_material roles: {missing_roles}")
    checks["material_count"] = len(profiles)
    checks["material_roles"] = sorted(used_roles)

    # 2. Lightmap PNG quality audit (1024x1024, non-flat AO/Sky/Lamp channels)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    lm_img = bpy.data.images.load(str(lm_path), check_existing=False)
    lw, lh = lm_img.size
    lm_buf = np.empty(lw * lh * 4, dtype=np.float32)
    lm_img.pixels.foreach_get(lm_buf)
    bpy.data.images.remove(lm_img)
    lm_rgba = lm_buf.reshape(lh, lw, 4)
    if (lw, lh) != (1024, 1024):
        failures.append(f"{asset_id}: lightmap.png resolution {lw}x{lh} != 1024x1024")
    ao_mean = float(lm_rgba[:, :, 0].mean())
    ao_std = float(lm_rgba[:, :, 0].std())
    sky_mean = float(lm_rgba[:, :, 1].mean())
    lamp_p95 = float(np.percentile(lm_rgba[:, :, 2], 95))
    if not geometry_only:
        if ao_std < 0.015:
            failures.append(f"{asset_id}: lightmap AO channel looks flat (std={ao_std:.4f})")
        if sky_mean < 0.15 or sky_mean > 0.99:
            failures.append(f"{asset_id}: lightmap Sky channel out of range (mean={sky_mean:.3f})")
        if lamp_p95 < 0.04:
            failures.append(f"{asset_id}: lightmap LampGI channel has no emissive/lamp bounce (p95={lamp_p95:.3f})")
    checks["lightmap"] = {
        "size": [lw, lh],
        "samples": lm_spp,
        "ao_mean": round(ao_mean, 3),
        "ao_std": round(ao_std, 4),
        "sky_mean": round(sky_mean, 3),
        "lamp_p95": round(lamp_p95, 3),
    }

    # 3. Fresh master.glb import: bounds, grounding, tris, normals, manifold, watertight, 100% DX12 outward normals!
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not objs:
        failures.append(f"{asset_id}: imported master.glb has 0 mesh objects")
        return {"id": asset_id, "passed": False, "failures": failures, "checks": checks}

    total_tris = 0
    degen_tris = 0
    max_n_err = 0.0
    non_manifold_total = 0
    boundary_solid_total = 0
    total_solid_comps = 0
    inverted_solid_comps = 0
    flipped_corner_normals = 0
    uv1_out_of_bounds = 0
    all_pts = []
    aisle_visual_blocked = False

    for o in objs:
        mesh = o.data
        mesh.calc_loop_triangles()
        tris = len(mesh.loop_triangles)
        total_tris += tris

        mat_names = [
            (m.name.rsplit(".", 1)[0] if m.name.rsplit(".", 1)[-1].isdigit() else m.name)
            for m in mesh.materials if m is not None
        ]
        obj_roles = {profiles[mn]["city_material"] for mn in mat_names if mn in profiles}
        is_glass = "arch_glass" in obj_roles

        # World-space vertices & triangle winding/normal agreement
        coords = np.empty((len(mesh.vertices), 3), dtype=np.float64)
        mesh.vertices.foreach_get("co", coords.ravel())
        M = np.asarray(o.matrix_world, dtype=np.float64)
        n_mat = np.linalg.inv(M[:3, :3]).T
        wpts = coords @ M[:3, :3].T + M[:3, 3]
        all_pts.append(wpts)

        # Gantry visual drive-through aisle clearance check (X in [-3.25, +3.25], Z in [0.40, 6.00] must be 100% open!)
        if asset_id == "lunar_cargo_gantry":
            in_aisle = (
                (np.abs(wpts[:, 0]) < 3.25)
                & (np.abs(wpts[:, 1]) <= 6.01)
                & (wpts[:, 2] > 0.40)
                & (wpts[:, 2] < 6.00)
            )
            if in_aisle.any():
                aisle_visual_blocked = True
                failures.append(
                    f"{asset_id}: visual object {o.name} intrudes into >=6.5 m rover drive-through aisle ({int(in_aisle.sum())} verts)"
                )

        loops_v = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", loops_v)
        tri_l = np.empty((tris, 3), dtype=np.int32)
        mesh.loop_triangles.foreach_get("loops", tri_l.ravel())
        tri_p = wpts[loops_v[tri_l]]
        cross = np.cross(tri_p[:, 1] - tri_p[:, 0], tri_p[:, 2] - tri_p[:, 0])
        areas = 0.5 * np.linalg.norm(cross, axis=1)
        degen_tris += int((areas < 1e-8).sum())

        cnorm = np.empty((len(mesh.loops), 3), dtype=np.float64)
        mesh.corner_normals.foreach_get("vector", cnorm.ravel())
        wnorm = cnorm @ n_mat.T
        nlen = np.linalg.norm(wnorm, axis=1)
        if len(nlen):
            max_n_err = max(max_n_err, float(np.max(np.abs(nlen - 1.0))))
        # Verify corner normals agree with geometric triangle winding (catches inverted custom normals!)
        valid_t = areas >= 1e-8
        if valid_t.any():
            fn = cross[valid_t] / (2.0 * areas[valid_t, None])
            cn_tri = wnorm[tri_l[valid_t]]
            dots = np.einsum("ij,ikj->ik", fn, cn_tri)
            flipped_corner_normals += int((dots < -0.05).sum())

        # Manifold, watertight & signed-volume outward-normal check in world space after welding glTF seam splits
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.transform(o.matrix_world)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        nm_edges = sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)
        b_edges = sum(1 for e in bm.edges if e.is_boundary)
        if nm_edges > 0:
            non_manifold_total += nm_edges
            failures.append(f"{asset_id}: {o.name} has {nm_edges} non-manifold edges")
        if not is_glass and b_edges > 0:
            boundary_solid_total += b_edges
            failures.append(f"{asset_id}: solid object {o.name} has {b_edges} open boundary edges (not watertight)")
        comps, inv = _check_outward_components(bm, f"{asset_id}/{o.name}", is_glass, failures)
        total_solid_comps += comps
        inverted_solid_comps += inv
        bm.free()

        # UV1 presence & [0, 1] bounds check on opaque receivers
        if not is_glass:
            uv1 = mesh.uv_layers.get("UVLightmap") or (mesh.uv_layers[1] if len(mesh.uv_layers) >= 2 else None)
            if uv1 is None:
                failures.append(f"{asset_id}: object {o.name} missing UVLightmap (UV1)")
            else:
                if uv1.name != "UVLightmap":
                    uv1.name = "UVLightmap"
                uarr = np.empty((len(mesh.loops), 2), dtype=np.float32)
                uv1.data.foreach_get("uv", uarr.ravel())
                if len(uarr) and (uarr.min() < -0.002 or uarr.max() > 1.002):
                    uv1_out_of_bounds += 1

        # Verify every material exists in source.json material_profiles
        for mat in mesh.materials:
            if mat is None:
                failures.append(f"{asset_id}: object {o.name} has empty material slot")
                continue
            bname = mat.name.rsplit(".", 1)[0] if mat.name.rsplit(".", 1)[-1].isdigit() else mat.name
            if mat.name not in profiles and bname not in profiles:
                failures.append(f"{asset_id}: object {o.name} material {mat.name!r} missing from material_profiles")

    if total_tris > gate["tri_max"]:
        failures.append(f"{asset_id}: LOD0 tris {total_tris:,} > budget {gate['tri_max']:,}")
    if total_tris < gate["tri_min"]:
        failures.append(f"{asset_id}: LOD0 tris {total_tris:,} < detail floor {gate['tri_min']:,}")
    if total_tris != int(src.get("triangles", -1)):
        failures.append(f"{asset_id}: source.json triangles ({src.get('triangles')}) != master.glb ({total_tris})")
    if degen_tris > 0:
        failures.append(f"{asset_id}: {degen_tris} degenerate zero-area triangles")
    if max_n_err > 1e-3:
        failures.append(f"{asset_id}: invalid unit normals (max_n_err={max_n_err:.6f})")
    if flipped_corner_normals > 0:
        failures.append(f"{asset_id}: {flipped_corner_normals} corner normals inverted relative to geometric face normal")
    if uv1_out_of_bounds > 0:
        failures.append(f"{asset_id}: {uv1_out_of_bounds} objects have UV1 outside [0, 1]")

    # Bounds & grounding audit
    pts = np.vstack(all_pts)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    sz = hi - lo
    if abs(float(lo[2])) > 0.0015:
        failures.append(f"{asset_id}: not grounded at Z=0.000 (lo[2]={lo[2]:.5f})")
    src_lo, src_hi = np.array(src["bounds_z_up"][0]), np.array(src["bounds_z_up"][1])
    if np.max(np.abs(lo - src_lo)) > 0.003 or np.max(np.abs(hi - src_hi)) > 0.003:
        failures.append(f"{asset_id}: GLB bounds disagree with source.json bounds_z_up")
    tx, ty, tz = gate["target_size"]
    if abs(sz[0] - tx) > gate["tol_xy"] or abs(sz[1] - ty) > gate["tol_xy"] or abs(sz[2] - tz) > gate["tol_z"]:
        failures.append(
            f"{asset_id}: size {np.round(sz, 3).tolist()} outside target {[tx, ty, tz]} "
            f"(tol xy={gate['tol_xy']}, z={gate['tol_z']})"
        )

    # 4. Collision wall-hull raycast audit
    col_report = audit_collision(asset_id, col_path, gate, failures)

    # 5. Real 5/5 cook.py LOD decimation & surface-deviation audit (using exact solarpunk.json ratios!)
    cook.MATERIAL_MAP = {m.name: idx for idx, m in enumerate(bpy.data.materials)}
    raw = np.concatenate([cook.extract(o) for o in objs])
    stree = cook.surface_tree(raw)
    ssamples = cook.surface_samples(raw)
    scale = float(np.linalg.norm(hi - lo))
    lod_report = []
    for lvl, ratio in enumerate(COOK_LOD_RATIOS):
        parts = []
        for o in objs:
            res = cook.reduce_object(o, ratio, lvl)
            if res is not None and len(res):
                parts.append(res)
        if not parts:
            failures.append(f"{asset_id}: LOD{lvl} empty after cook.reduce_object")
            continue
        low = np.concatenate(parts)
        try:
            _clean, lmeta = cook.audit(raw, low, scale, stree, ssamples, lvl, relaxed=False)
            lod_report.append({
                "lod": lvl,
                "tris": lmeta["triangles"],
                "p95_m": round(lmeta["sampled_surface_p95_m"], 4),
                "limit_m": round(lmeta["surface_p95_limit_m"], 4),
            })
        except Exception as exc:
            failures.append(f"{asset_id}: LOD{lvl} cook.audit FAILED: {exc}")

    # 6. Audit master.blend for exact UV1 0-overlap (1024x1024) + planar outward arch_glass quads (0.0 mm warp!)
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    blend_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    bake_objs = [
        o for o in blend_objs
        if not any(m and m.get("city_material") in ("arch_glass", "arch_water") for m in o.data.materials)
    ]
    _, _, _, uv1_conflicts = receivers(bake_objs, 1024)
    if uv1_conflicts != 0:
        failures.append(f"{asset_id}: UV1 UVLightmap has {uv1_conflicts} overlapping texels on 1024x1024 grid")

    glass_quads = 0
    glass_max_warp_mm = 0.0
    glass_outward_ok = True
    if gate["require_glass"]:
        cockpit_ref = Vector((1.85, 0.0, 1.65))
        glass_objs = [
            o for o in blend_objs
            if any(m and m.get("city_material") == "arch_glass" for m in o.data.materials)
        ]
        for go in glass_objs:
            mesh = go.data
            for poly in mesh.polygons:
                if len(poly.vertices) != 4:
                    failures.append(f"{asset_id}: arch_glass polygon {poly.index} is not a quad ({len(poly.vertices)} verts)")
                    continue
                glass_quads += 1
                q = [go.matrix_world @ mesh.vertices[vi].co for vi in poly.vertices]
                n = (q[1] - q[0]).cross(q[2] - q[0])
                if n.length > 1e-8:
                    n.normalize()
                    glass_max_warp_mm = max(glass_max_warp_mm, abs((q[3] - q[0]).dot(n)) * 1000.0)
                    ctr = (q[0] + q[1] + q[2] + q[3]) * 0.25
                    if n.dot(ctr - cockpit_ref) <= 0.0:
                        glass_outward_ok = False
                        failures.append(f"{asset_id}: arch_glass quad {poly.index} faces INWARD (must face outward for DX12!)")
        if glass_quads == 0 or glass_max_warp_mm > 0.01:
            failures.append(
                f"{asset_id}: arch_glass planarity failed: quads={glass_quads}, max_warp={glass_max_warp_mm:.5f} mm (must be ~0.0 mm)"
            )

    checks.update({
        "triangles_lod0": total_tris,
        "tri_max": gate["tri_max"],
        "degenerate_tris": degen_tris,
        "max_normal_err": round(max_n_err, 6),
        "non_manifold_edges": non_manifold_total,
        "solid_boundary_edges": boundary_solid_total,
        "solid_components": total_solid_comps,
        "inverted_solid_components": inverted_solid_comps,
        "flipped_corner_normals": flipped_corner_normals,
        "uv1_overlaps": int(uv1_conflicts),
        "bounds_z_up": [np.round(lo, 4).tolist(), np.round(hi, 4).tolist()],
        "size_m": np.round(sz, 3).tolist(),
        "collision": col_report,
        "glass_quads": glass_quads,
        "glass_max_warp_mm": round(glass_max_warp_mm, 5),
        "glass_outward_ok": glass_outward_ok,
        "aisle_visual_clear": not aisle_visual_blocked,
        "lods": lod_report,
    })

    passed = len(failures) == 0
    print(
        f"[CHECK] {asset_id:18s}: {'PASS' if passed else 'FAIL'} | "
        f"tris={total_tris:5,d}/{gate['tri_max']:,d} | size={checks['size_m']} | lo.z={lo[2]:.4f} | "
        f"nm={non_manifold_total} | bnd={boundary_solid_total} | out_comps={total_solid_comps - inverted_solid_comps}/{total_solid_comps} | "
        f"uv1_ov={uv1_conflicts} | col={col_report['blocked_rays']}/{col_report['total_rays']} | "
        f"lods={len(lod_report)}/5 | glass={glass_max_warp_mm:.4f}mm({glass_quads}q)",
        flush=True,
    )
    for f in failures:
        print(f"  FAIL: {f}", flush=True)
    return {"id": asset_id, "passed": passed, "failures": failures, "checks": checks}


def run_all_audits(out_root: Path, require_sheet: bool = True, geometry_only: bool = False) -> dict:
    here = Path(__file__).resolve().parent
    global_failures: list[str] = []
    check_lf_only(
        [here / "build_lunar_colony_infra.py", here / "check_lunar_colony_infra.py"],
        global_failures,
    )

    if require_sheet and not geometry_only:
        sheet_path = out_root / "review_colony_infra.png"
        if not sheet_path.is_file() or sheet_path.stat().st_size < 16384:
            global_failures.append(f"Missing or invalid 3x2 studio review sheet: {sheet_path}")

    results = {}
    for aid in ("lunar_reactor", "lunar_cargo_gantry", "lunar_rover"):
        results[aid] = audit_asset(aid, out_root, geometry_only=geometry_only)

    all_passed = (len(global_failures) == 0) and all(r["passed"] for r in results.values())
    summary = {
        "passed": all_passed,
        "global_failures": global_failures,
        "assets": results,
    }
    (out_root / "audit_colony_infra.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")

    print("\n" + "=" * 76, flush=True)
    print(f"LUNAR COLONY INFRASTRUCTURE AAA GATE: {'100% PASS (0 ERRORS)' if all_passed else 'FAIL'}", flush=True)
    for gf in global_failures:
        print(f"  GLOBAL FAIL: {gf}", flush=True)
    print("=" * 76, flush=True)
    if not all_passed:
        raise SystemExit(1)
    return summary


def main():
    DEFAULT_TMP.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = str(DEFAULT_TMP)
    os.environ["TEMP"] = str(DEFAULT_TMP)

    try:
        import bpy  # noqa: F401
    except ImportError:
        env = os.environ.copy()
        env["TMP"] = str(DEFAULT_TMP)
        env["TEMP"] = str(DEFAULT_TMP)
        cmd = [
            str(DEFAULT_BLENDER),
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "-P",
            str(Path(__file__).resolve()),
            "--",
            *sys.argv[1:],
        ]
        raise SystemExit(subprocess.run(cmd, env=env, check=False).returncode)

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--no-sheet", action="store_true")
    p.add_argument("--geometry-only", action="store_true")
    args = p.parse_args(argv)
    run_all_audits(args.out, require_sheet=not args.no_sheet, geometry_only=args.geometry_only)


if __name__ == "__main__":
    main()
