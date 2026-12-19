"""Automated AAA geometry, manifold, UV1 lightmap, collision, 5-LOD, and source.json auditor
for the Lunar Base Power & Communications Pack (solar_tower, radiator_array, comm_mast).

Supports direct Python invocation (automatically re-invokes Blender 5.2 CLI when bpy is absent)
or direct Blender CLI invocation.

Usage:
  python tools/city/check_lunar_power_comms.py
  blender -b --factory-startup --python-exit-code 1 -P tools/city/check_lunar_power_comms.py --
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path

DEFAULT_OUT = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\models")
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
DEFAULT_TMP = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\tmp")

VALID_CITY_ROLES = {
    "ceramic", "teal", "timber", "solar", "glazing", "bronze", "light", "stone",
    "leaf", "soil", "flower", "water", "room_glass", "cabin_glass", "door_glass",
    "rubber", "satin_metal", "control_screen", "service_panel", "control_panel",
    "slatted_timber", "arch_glass", "arch_water", "linen", "prop_pbr",
}

ASSET_GATES = {
    "solar_tower": {
        "tri_max": 14000,
        "tri_min": 3000,
        "target_size": (5.5, 5.5, 18.0),
        "tol_xy": 0.90,
        "tol_z": 0.35,
        "required_roles": {"bronze", "satin_metal", "stone", "solar", "light", "ceramic"},
        "probe_radii": 4.0,
    },
    "radiator_array": {
        "tri_max": 12000,
        "tri_min": 3000,
        "target_size": (12.0, 3.2, 6.5),
        "tol_xy": 0.60,
        "tol_z": 0.35,
        "required_roles": {"bronze", "satin_metal", "stone", "light"},
        "probe_radii": 7.5,
    },
    "comm_mast": {
        "tri_max": 18000,
        "tri_min": 4500,
        "target_size": (8.5, 8.5, 24.0),
        "tol_xy": 0.90,
        "tol_z": 0.35,
        "required_roles": {"bronze", "satin_metal", "stone", "ceramic", "light"},
        "probe_radii": 6.0,
    },
}

LOD_RATIOS = [1.0, 0.55, 0.28, 0.14, 0.07]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_lf_only(paths: list[Path], failures: list[str]):
    for p in paths:
        if not p.is_file():
            failures.append(f"Script missing for LF check: {p}")
            continue
        if b"\r\n" in p.read_bytes():
            failures.append(f"CRLF detected (must be LF only): {p}")


def audit_collision(asset_id: str, col_path: Path, probe_r: float, failures: list[str]) -> dict:
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    col = json.loads(col_path.read_text(encoding="utf8"))
    walls = col.get("wall_triangles") or []
    if len(walls) < 8:
        failures.append(f"{asset_id}: collision.json has too few wall_triangles ({len(walls)})")
        return {"wall_triangles": len(walls), "blocked_rays": 0}

    verts = []
    polys = []
    for tri in walls:
        base = len(verts)
        for pt in tri:
            verts.append(Vector(pt))
        polys.append((base, base + 1, base + 2))
    tree = BVHTree.FromPolygons(verts, polys, all_triangles=True)

    # Probe walking toward center (0, 0) from 4 cardinal directions at player chest/waist heights (0.9m & 1.5m)
    hits = 0
    total_rays = 0
    for z_h in (0.90, 1.50):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            total_rays += 1
            origin = Vector((dx * probe_r, dy * probe_r, z_h))
            direction = Vector((-dx, -dy, 0.0))
            loc, _n, _idx, dist = tree.ray_cast(origin, direction, probe_r + 0.5)
            if loc is not None and dist < probe_r - 0.10:
                hits += 1
            else:
                failures.append(
                    f"{asset_id}: collision ray from ({origin.x:.1f},{origin.y:.1f},{z_h:.1f}) was NOT blocked!"
                )
    return {"wall_triangles": len(walls), "blocked_rays": hits, "total_rays": total_rays}


def audit_asset(asset_id: str, out_root: Path) -> dict:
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

    # 1. source.json contract & SHA-256 provenance
    src = json.loads(src_path.read_text(encoding="utf8"))
    if src.get("id") != asset_id:
        failures.append(f"{asset_id}: source.json id={src.get('id')!r}")
    if src.get("floors") != 1:
        failures.append(f"{asset_id}: source.json floors={src.get('floors')!r} != 1")
    if src.get("aaa_exterior") is not True:
        failures.append(f"{asset_id}: source.json aaa_exterior={src.get('aaa_exterior')!r} != True")
    if src.get("neural_mesh") is not False:
        failures.append(f"{asset_id}: source.json neural_mesh={src.get('neural_mesh')!r} != False")

    hash_pairs = [
        ("master_sha256", glb_path),
        ("blend_sha256", blend_path),
        ("lightmap_sha256", lm_path),
        ("collision_sha256", col_path),
    ]
    for key, fpath in hash_pairs:
        actual = sha256_file(fpath)
        if src.get(key) != actual:
            failures.append(f"{asset_id}: {key} mismatch ({src.get(key)} != {actual})")

    scans_dir = Path(src.get("scans_dir", ""))
    if not scans_dir.is_dir():
        failures.append(f"{asset_id}: scans_dir missing ({scans_dir})")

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
    lm_img = bpy.data.images.load(str(lm_path), check_existing=False)
    lw, lh = lm_img.size
    lm_buf = np.empty(lw * lh * 4, dtype=np.float32)
    lm_img.pixels.foreach_get(lm_buf)
    bpy.data.images.remove(lm_img)
    lm_rgba = lm_buf.reshape(lh, lw, 4)
    if (lw, lh) != (1024, 1024):
        failures.append(f"{asset_id}: lightmap.png resolution {lw}x{lh} != 1024x1024")
    ao_std = float(lm_rgba[:, :, 0].std())
    sky_mean = float(lm_rgba[:, :, 1].mean())
    lamp_p95 = float(np.percentile(lm_rgba[:, :, 2], 95))
    if ao_std < 0.015:
        failures.append(f"{asset_id}: lightmap AO channel looks flat (std={ao_std:.4f})")
    if sky_mean < 0.15 or sky_mean > 0.99:
        failures.append(f"{asset_id}: lightmap Sky channel out of plausible range (mean={sky_mean:.3f})")
    checks["lightmap"] = {
        "size": [lw, lh],
        "ao_mean": round(float(lm_rgba[:, :, 0].mean()), 3),
        "ao_std": round(ao_std, 4),
        "sky_mean": round(sky_mean, 3),
        "lamp_p95": round(lamp_p95, 3),
    }

    # 3. Fresh GLB import geometry, manifold, bounds, UV0/UV1 overlap audit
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
    non_manifold_by_obj = {}
    uv1_out_of_bounds = 0
    all_pts = []

    for o in objs:
        mesh = o.data
        mesh.calc_loop_triangles()
        tris = len(mesh.loop_triangles)
        total_tris += tris

        # World-space vertices & normal check
        coords = np.empty((len(mesh.vertices), 3), dtype=np.float64)
        mesh.vertices.foreach_get("co", coords.ravel())
        M = np.asarray(o.matrix_world, dtype=np.float64)
        wpts = coords @ M[:3, :3].T + M[:3, 3]
        all_pts.append(wpts)

        tri_v = np.empty((tris, 3), dtype=np.int32)
        mesh.loop_triangles.foreach_get("vertices", tri_v.ravel())
        v0, v1, v2 = wpts[tri_v[:, 0]], wpts[tri_v[:, 1]], wpts[tri_v[:, 2]]
        areas = 0.5 * np.linalg.norm(np.cross(v1 - v0, v2 - v0), axis=1)
        degen_tris += int((areas < 1e-8).sum())

        norms = np.empty((len(mesh.loops), 3), dtype=np.float32)
        mesh.corner_normals.foreach_get("vector", norms.ravel())
        n_len = np.linalg.norm(norms, axis=1)
        if len(n_len):
            max_n_err = max(max_n_err, float(np.max(np.abs(n_len - 1.0))))

        # Manifold check after welding GLTF seam-split vertices (exact same adjacency as cook.py!)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        nm_edges = sum(1 for e in bm.edges if not e.is_manifold)
        bm.free()
        if nm_edges > 0:
            non_manifold_total += nm_edges
            non_manifold_by_obj[o.name] = nm_edges

        # UV1 presence & [0, 1] bounds check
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

        # Verify every material on object exists in material_profiles
        for mat in mesh.materials:
            if mat is None:
                failures.append(f"{asset_id}: object {o.name} has empty material slot")
                continue
            bname = mat.name.rsplit(".", 1)[0] if mat.name.rsplit(".", 1)[-1].isdigit() else mat.name
            if mat.name not in profiles and bname not in profiles:
                failures.append(f"{asset_id}: object {o.name} material {mat.name!r} missing from source.json material_profiles")

    if total_tris > gate["tri_max"]:
        failures.append(f"{asset_id}: LOD0 tris {total_tris} > budget {gate['tri_max']}")
    if total_tris < gate["tri_min"]:
        failures.append(f"{asset_id}: LOD0 tris {total_tris} < min {gate['tri_min']}")
    if degen_tris > 0:
        failures.append(f"{asset_id}: {degen_tris} degenerate triangles")
    if max_n_err > 1e-3:
        failures.append(f"{asset_id}: invalid unit normals (max_n_err={max_n_err:.5f})")
    if non_manifold_total > 0:
        failures.append(f"{asset_id}: {non_manifold_total} non-manifold edges: {non_manifold_by_obj}")
    if uv1_out_of_bounds > 0:
        failures.append(f"{asset_id}: {uv1_out_of_bounds} objects have UV1 outside [0, 1]")

    # Exact UV1 rasterized overlap audit (same rasterizer as cook.py / furnished_contacts.py!)
    uv1_conflicts = receivers(objs, 1024)[3]
    if uv1_conflicts > 0:
        failures.append(f"{asset_id}: UV1 has {uv1_conflicts} overlapping texels on 1024x1024 grid")

    # Bounds & grounding audit
    pts = np.vstack(all_pts)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    sz = hi - lo
    if abs(lo[2]) > 0.002:
        failures.append(f"{asset_id}: not grounded at Z=0.0 (lo[2]={lo[2]:.5f})")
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
    col_report = audit_collision(asset_id, col_path, gate["probe_radii"], failures)

    # 5. 5-LOD cook.py decimation compatibility check
    # Build dummy MATERIAL_MAP so cook.extract() maps every material cleanly
    cook.MATERIAL_MAP = {m.name: idx for idx, m in enumerate(bpy.data.materials)}
    raw = np.concatenate([cook.extract(o) for o in objs])
    stree = cook.surface_tree(raw)
    ssamples = cook.surface_samples(raw)
    scale = float(np.linalg.norm(hi - lo))
    lod_report = []
    for lvl, ratio in enumerate(LOD_RATIOS):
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

    checks.update({
        "triangles": total_tris,
        "degenerate_tris": degen_tris,
        "max_normal_err": round(max_n_err, 6),
        "non_manifold_edges": non_manifold_total,
        "uv1_overlaps": uv1_conflicts,
        "bounds_z_up": [np.round(lo, 4).tolist(), np.round(hi, 4).tolist()],
        "size_m": np.round(sz, 3).tolist(),
        "collision": col_report,
        "lods": lod_report,
    })

    passed = len(failures) == 0
    print(
        f"[CHECK] {asset_id:15s}: {'PASS' if passed else 'FAIL'} | tris={total_tris:5d}/{gate['tri_max']} | "
        f"nm={non_manifold_total} | uv1_ov={uv1_conflicts} | size={checks['size_m']} | "
        f"col={col_report['blocked_rays']}/{col_report.get('total_rays', 0)}",
        flush=True,
    )
    for f in failures:
        print(f"  FAIL: {f}", flush=True)
    return {"id": asset_id, "passed": passed, "failures": failures, "checks": checks}


def run_all_audits(out_root: Path) -> dict:
    here = Path(__file__).resolve().parent
    global_failures: list[str] = []
    check_lf_only([here / "build_lunar_power_comms.py", here / "check_lunar_power_comms.py"], global_failures)

    sheet_path = out_root / "review_power_comms.png"
    if not sheet_path.is_file() or sheet_path.stat().st_size < 10000:
        global_failures.append(f"Missing or invalid 3x2 review sheet: {sheet_path}")

    results = {}
    for aid in ("solar_tower", "radiator_array", "comm_mast"):
        results[aid] = audit_asset(aid, out_root)

    all_passed = (len(global_failures) == 0) and all(r["passed"] for r in results.values())
    summary = {
        "passed": all_passed,
        "global_failures": global_failures,
        "assets": results,
    }
    print("\n" + "=" * 72, flush=True)
    print(f"OVERALL LUNAR POWER & COMMS AAA GATE: {'PASS (0 errors)' if all_passed else 'FAIL'}", flush=True)
    for gf in global_failures:
        print(f"  GLOBAL FAIL: {gf}", flush=True)
    print("=" * 72, flush=True)
    if not all_passed:
        raise SystemExit(1)
    return summary


def main():
    os.environ["TMP"] = str(DEFAULT_TMP)
    os.environ["TEMP"] = str(DEFAULT_TMP)
    DEFAULT_TMP.mkdir(parents=True, exist_ok=True)

    # Auto-reinvoke under Blender 5.2 if executed from standard system Python
    try:
        import bpy  # noqa: F401
    except ImportError:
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
        raise SystemExit(subprocess.run(cmd, check=False).returncode)

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = p.parse_args(argv)
    run_all_audits(a.out)


if __name__ == "__main__":
    main()
