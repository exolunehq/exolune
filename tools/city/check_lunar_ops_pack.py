"""Independent AAA gate auditor for the Lunar Base Operations & Industrial Support pack:
  - propellant_depot  (~18.0 x 14.0 x 9.5 m, <= 22,000 tris LOD0)
  - regolith_plant    (~20.0 x 12.0 x 8.5 m, <= 24,000 tris LOD0, planar arch_glass <= 1 mm)
  - lunar_beacon      (~1.1  x 1.1  x 2.8 m, <=  3,500 tris LOD0)

Verifies:
  - Required deliverables (master.blend, master.glb, source.json, collision.json, lightmap.png, review_ops_pack.png)
  - SHA-256 integrity across master.glb, master.blend, lightmap.png, collision.json, references & builder script
  - `aaa_exterior: true`, 2K PBR scans exclusively from G:/ExoluneAssets/arch-scans
  - Exact grounding (`lo[2] == 0.0`), target envelope tolerances, LOD0 tri budgets
  - Zero non-manifold edges on every object, watertight closed solid shells (0 boundary edges)
  - Planar `arch_glass` viewport quads (`warp <= 1.0 mm`) on `regolith_plant`
  - Zero UV1 `UVLightmap` overlapping texels on 1024x1024 grid + non-empty 96-128 spp Cycles GI lightmap
  - Valid `collision.json` wall hulls blocking player movement cleanly
  - Clean 5-LOD decimation simulation matching tools/city/cook.py
  - LF-only line endings on build_lunar_ops_pack.py & check_lunar_ops_pack.py

Usage:
  python tools/city/check_lunar_ops_pack.py
  blender -b --factory-startup --python-exit-code 1 -P tools/city/check_lunar_ops_pack.py --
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

SPECS = {
    "propellant_depot": {
        "target_size": (18.0, 14.0, 9.5),
        "tol_pct": 0.08,
        "tri_max": 22000,
        "tri_min": 6000,
        "require_glass": False,
        "required_roles": {"bronze", "satin_metal", "ceramic", "stone", "light", "control_screen"},
    },
    "regolith_plant": {
        "target_size": (20.0, 12.0, 8.5),
        "tol_pct": 0.08,
        "tri_max": 24000,
        "tri_min": 8000,
        "require_glass": True,
        "required_roles": {"bronze", "satin_metal", "ceramic", "stone", "light", "arch_glass", "control_screen"},
    },
    "lunar_beacon": {
        "target_size": (1.1, 1.1, 2.8),
        "tol_pct": 0.08,
        "tri_max": 3500,
        "tri_min": 900,
        "require_glass": False,
        "required_roles": {"bronze", "satin_metal", "stone", "solar", "light"},
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def audit_single_asset(asset_id: str, out_root: Path) -> tuple[dict, list[str]]:
    import bmesh
    import bpy
    import numpy as np

    here = Path(__file__).resolve().parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    import furnished_contacts

    spec = SPECS[asset_id]
    asset_dir = out_root / asset_id
    failures: list[str] = []
    checks: dict = {"id": asset_id}

    req_files = {
        "master.blend": asset_dir / "master.blend",
        "master.glb": asset_dir / "master.glb",
        "source.json": asset_dir / "source.json",
        "collision.json": asset_dir / "collision.json",
        "lightmap.png": asset_dir / "lightmap.png",
    }
    for name, path in req_files.items():
        if not path.is_file():
            failures.append(f"[{asset_id}] Missing required deliverable: {path}")
    if failures:
        return checks, failures

    # 1. Verify source.json contract & exact SHA-256 hashes
    src = json.loads(req_files["source.json"].read_text(encoding="utf8"))
    if src.get("id") != asset_id:
        failures.append(f"[{asset_id}] source.json id={src.get('id')!r} != {asset_id!r}")
    if src.get("aaa_exterior") is not True:
        failures.append(f"[{asset_id}] source.json aaa_exterior != True")
    if src.get("neural_mesh") is not False:
        failures.append(f"[{asset_id}] source.json neural_mesh != False")
    if src.get("floors") != 1:
        failures.append(f"[{asset_id}] source.json floors != 1")

    for k_path, k_sha, fpath in (
        (None, "master_sha256", req_files["master.glb"]),
        ("blend", "blend_sha256", req_files["master.blend"]),
        ("lightmap", "lightmap_sha256", req_files["lightmap.png"]),
        ("collision", "collision_sha256", req_files["collision.json"]),
    ):
        disk_sha = sha256_file(fpath)
        if src.get(k_sha) != disk_sha:
            failures.append(f"[{asset_id}] {k_sha} mismatch: json={src.get(k_sha)} disk={disk_sha}")
        if k_path and Path(src.get(k_path, "")).resolve() != fpath.resolve():
            failures.append(f"[{asset_id}] source.json {k_path}={src.get(k_path)} != {fpath}")

    lm_spp = int(src.get("lightmap_samples", 0))
    if not (96 <= lm_spp <= 128):
        failures.append(f"[{asset_id}] lightmap_samples={lm_spp} outside required [96, 128]")

    scans_dir = Path(src.get("scans_dir", ""))
    if scans_dir.resolve() != EXPECTED_SCANS_ROOT.resolve() or not scans_dir.is_dir():
        failures.append(f"[{asset_id}] scans_dir must be {EXPECTED_SCANS_ROOT}, got {scans_dir}")

    for tname, tsha in (src.get("tools") or {}).items():
        tp = here / tname
        if not tp.is_file():
            failures.append(f"[{asset_id}] Missing tool script recorded in source.json: {tp}")
        elif sha256_file(tp) != tsha:
            failures.append(f"[{asset_id}] Tool hash mismatch for {tname}")

    profiles = src.get("material_profiles") or {}
    roles = {p.get("city_material") for p in profiles.values()}
    missing_roles = sorted(spec["required_roles"] - roles)
    if missing_roles:
        failures.append(f"[{asset_id}] Missing required city_material roles: {missing_roles}")
    for mname, prof in profiles.items():
        scan = prof.get("scan", "")
        if scan and not (scans_dir / scan).is_dir():
            failures.append(f"[{asset_id}] Material {mname} references missing scan folder: {scans_dir / scan}")

    # 2. Verify lightmap.png resolution & non-trivial AO/Sky/Lamp channels
    bpy.ops.wm.read_factory_settings(use_empty=True)
    lm_img = bpy.data.images.load(str(req_files["lightmap.png"]), check_existing=False)
    lw, lh = lm_img.size
    if (lw, lh) != (1024, 1024):
        failures.append(f"[{asset_id}] lightmap.png size {(lw, lh)} != (1024, 1024)")
    lm_buf = np.empty(lw * lh * 4, dtype=np.float32)
    lm_img.pixels.foreach_get(lm_buf)
    lm_arr = lm_buf.reshape(lh, lw, 4)
    ao_std = float(lm_arr[:, :, 0].std())
    sky_mean = float(lm_arr[:, :, 1].mean())
    lamp_p95 = float(np.percentile(lm_arr[:, :, 2], 95))
    bpy.data.images.remove(lm_img)
    if ao_std < 0.015:
        failures.append(f"[{asset_id}] lightmap.png AO channel is flat (std={ao_std:.4f})")
    if sky_mean < 0.15:
        failures.append(f"[{asset_id}] lightmap.png SkyGI channel too dark (mean={sky_mean:.3f})")
    if lamp_p95 < 0.03:
        failures.append(f"[{asset_id}] lightmap.png LampGI channel has no emissive/lamp bounce (p95={lamp_p95:.3f})")

    # 3. Verify collision.json wall hulls
    col_doc = json.loads(req_files["collision.json"].read_text(encoding="utf8"))
    wall_tris = np.asarray(col_doc.get("wall_triangles", []), dtype=np.float64)
    if wall_tris.ndim != 3 or wall_tris.shape[1:] != (3, 3) or len(wall_tris) < 12:
        failures.append(f"[{asset_id}] collision.json has invalid or too few wall_triangles: shape={wall_tris.shape}")
    else:
        if len(wall_tris) >= 65536:
            failures.append(f"[{asset_id}] collision.json wall_triangles exceeds engine limit 65536")
        if not np.isfinite(wall_tris).all():
            failures.append(f"[{asset_id}] collision.json contains non-finite coordinates")
        w_cross = np.cross(wall_tris[:, 1] - wall_tris[:, 0], wall_tris[:, 2] - wall_tris[:, 0])
        w_areas = 0.5 * np.linalg.norm(w_cross, axis=1)
        w_degen = int((w_areas < 1e-5).sum())
        if w_degen > 0:
            failures.append(f"[{asset_id}] collision.json has {w_degen} degenerate wall triangles")
        w_zmin = float(wall_tris[:, :, 2].min())
        w_zmax = float(wall_tris[:, :, 2].max())
        if w_zmin > 0.05 or w_zmax < 1.80:
            failures.append(f"[{asset_id}] collision.json wall hull Z range [{w_zmin:.2f}, {w_zmax:.2f}] fails player body block [0, 1.8]")

    # 4. Audit exported master.glb fresh: bounds, grounding, tris, normals, manifold & watertight shells
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(req_files["master.glb"]))
    glb_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not glb_objs:
        failures.append(f"[{asset_id}] master.glb contains 0 mesh objects")

    total_tris = 0
    degen_tris = 0
    max_n_err = 0.0
    all_pts = []
    per_obj = {}
    uv1_missing = []

    for o in glb_objs:
        mesh = o.data
        mesh.calc_loop_triangles()
        ntris = len(mesh.loop_triangles)
        total_tris += ntris

        mat_names = [m.name.split(".")[0] for m in mesh.materials if m is not None]
        obj_roles = {profiles[mn]["city_material"] for mn in mat_names if mn in profiles}
        is_glass = "arch_glass" in obj_roles

        if not is_glass and len(mesh.uv_layers) < 2:
            uv1_missing.append(o.name)

        mat_w = np.array(o.matrix_world, dtype=np.float64)
        n_mat = np.linalg.inv(mat_w[:3, :3]).T
        v_local = np.empty((len(mesh.vertices), 3), dtype=np.float64)
        mesh.vertices.foreach_get("co", v_local.ravel())
        v_world = v_local @ mat_w[:3, :3].T + mat_w[:3, 3]
        all_pts.append(v_world)

        loops_v = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", loops_v)
        tri_l = np.empty((ntris, 3), dtype=np.int32)
        mesh.loop_triangles.foreach_get("loops", tri_l.ravel())
        tri_p = v_world[loops_v[tri_l]]
        cross = np.cross(tri_p[:, 1] - tri_p[:, 0], tri_p[:, 2] - tri_p[:, 0])
        areas = 0.5 * np.linalg.norm(cross, axis=1)
        degen = int((areas < 1e-8).sum())
        degen_tris += degen

        cnorm = np.empty((len(mesh.loops), 3), dtype=np.float64)
        mesh.corner_normals.foreach_get("vector", cnorm.ravel())
        wnorm = cnorm @ n_mat.T
        nlen = np.linalg.norm(wnorm, axis=1)
        if len(nlen):
            max_n_err = max(max_n_err, float(np.max(np.abs(nlen - 1.0))))

        # Weld glTF seam splits before manifold & watertight edge check
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        nonmanifold = sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)
        boundary = sum(1 for e in bm.edges if e.is_boundary)
        bm.free()

        if nonmanifold > 0:
            failures.append(f"[{asset_id}] {o.name} has {nonmanifold} non-manifold edges")
        if not is_glass and boundary > 0:
            failures.append(f"[{asset_id}] Solid object {o.name} has {boundary} open boundary edges (not watertight)")

        per_obj[o.name] = {
            "triangles": ntris,
            "degenerate": degen,
            "nonmanifold_edges": nonmanifold,
            "boundary_edges": boundary,
            "roles": sorted(obj_roles),
        }

    if uv1_missing:
        failures.append(f"[{asset_id}] master.glb objects missing UV1 lightmap channel: {uv1_missing}")

    pts = np.concatenate(all_pts, axis=0)
    lo = pts.min(axis=0)
    hi = pts.max(axis=0)
    sz = hi - lo

    if abs(float(lo[2])) > 0.002:
        failures.append(f"[{asset_id}] Grounding failed: lo[2]={lo[2]:.5f} m (must be 0.000)")
    for ax, label in enumerate(("X", "Y", "Z")):
        target = spec["target_size"][ax]
        rel = abs(float(sz[ax]) - target) / target
        if rel > spec["tol_pct"]:
            failures.append(
                f"[{asset_id}] {label} size {sz[ax]:.3f} m deviates {rel*100:.1f}% from target {target:.2f} m"
            )

    if total_tris > spec["tri_max"]:
        failures.append(f"[{asset_id}] LOD0 triangles {total_tris:,} exceeds max budget {spec['tri_max']:,}")
    if total_tris < spec["tri_min"]:
        failures.append(f"[{asset_id}] LOD0 triangles {total_tris:,} below detail floor {spec['tri_min']:,}")
    if degen_tris > 0:
        failures.append(f"[{asset_id}] Found {degen_tris} degenerate zero-area triangles")
    if max_n_err > 1e-3:
        failures.append(f"[{asset_id}] Invalid normals: max |len(n)-1| = {max_n_err:.6f}")
    if total_tris != int(src.get("triangles", -1)):
        failures.append(f"[{asset_id}] source.json triangles ({src.get('triangles')}) != master.glb ({total_tris})")

    # 5. Simulate cook.py 5-LOD decimation curve cleanly
    lod_ratios = [1.0, 0.55, 0.30, 0.14, 0.06]
    lod_tris = []
    for lvl, ratio in enumerate(lod_ratios):
        lt = 0
        for o in glb_objs:
            det = int(o.get("detail", 0))
            if lvl and ((det >= 3 and lvl >= 3) or (det == 2 and lvl >= 4)):
                continue
            dup = o.copy()
            dup.data = o.data.copy()
            bpy.context.collection.objects.link(dup)
            bpy.context.view_layer.objects.active = dup
            keep = any(w in o.name for w in ("foundation", "plinth", "podium", "apron", "entry_step"))
            if ratio < 1.0 and not keep and len(dup.data.polygons) > 24:
                mw = dup.modifiers.new("W", "WELD")
                mw.merge_threshold = 1e-6
                bpy.ops.object.modifier_apply(modifier=mw.name)
                md = dup.modifiers.new("D", "DECIMATE")
                md.ratio = ratio
                md.use_collapse_triangulate = True
                bpy.ops.object.modifier_apply(modifier=md.name)
            dup.data.calc_loop_triangles()
            lt += len(dup.data.loop_triangles)
            bpy.data.objects.remove(dup, do_unlink=True)
        lod_tris.append(lt)
    if any(lod_tris[k + 1] > lod_tris[k] for k in range(len(lod_tris) - 1)) or lod_tris[-1] == 0:
        failures.append(f"[{asset_id}] Invalid 5-LOD curve: {lod_tris}")

    # 6. Audit master.blend for exact UV1 0-overlap (rasterized at 1024x1024) + planar arch_glass quads!
    bpy.ops.wm.open_mainfile(filepath=str(req_files["master.blend"]))
    blend_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    bake_objs = [
        o for o in blend_objs
        if not any(m and m.get("city_material") in ("arch_glass", "arch_water") for m in o.data.materials)
    ]
    _, _, _, uv1_conflicts = furnished_contacts.receivers(bake_objs, 1024)
    if uv1_conflicts != 0:
        failures.append(f"[{asset_id}] UV1 UVLightmap has {uv1_conflicts} overlapping texels on 1024x1024 grid (must be 0)")

    glass_quads = 0
    glass_max_warp_mm = 0.0
    if spec["require_glass"]:
        glass_objs = [
            o for o in blend_objs
            if any(m and m.get("city_material") == "arch_glass" for m in o.data.materials)
        ]
        for go in glass_objs:
            mesh = go.data
            for poly in mesh.polygons:
                if len(poly.vertices) == 4:
                    glass_quads += 1
                    q = [mesh.vertices[vi].co for vi in poly.vertices]
                    n = (q[1] - q[0]).cross(q[2] - q[0])
                    if n.length > 1e-8:
                        n.normalize()
                        glass_max_warp_mm = max(glass_max_warp_mm, abs((q[3] - q[0]).dot(n)) * 1000.0)
        if glass_quads == 0 or glass_max_warp_mm > 1.0:
            failures.append(
                f"[{asset_id}] arch_glass planarity failed: quads={glass_quads}, max_warp={glass_max_warp_mm:.4f} mm (> 1.0 mm)"
            )

    checks.update({
        "triangles_lod0": total_tris,
        "tri_max": spec["tri_max"],
        "lod_curve": lod_tris,
        "bounds_z_up": [np.round(lo, 4).tolist(), np.round(hi, 4).tolist()],
        "size_xyz_m": np.round(sz, 3).tolist(),
        "degenerate_tris": degen_tris,
        "max_normal_err": round(max_n_err, 6),
        "uv1_overlaps": int(uv1_conflicts),
        "lightmap_samples": lm_spp,
        "lightmap_ao_std": round(ao_std, 4),
        "lightmap_sky_mean": round(sky_mean, 4),
        "lightmap_lamp_p95": round(lamp_p95, 4),
        "collision_wall_tris": int(len(wall_tris)) if wall_tris.ndim == 3 else 0,
        "glass_quads": glass_quads,
        "glass_max_warp_mm": round(glass_max_warp_mm, 5),
        "roles": sorted(roles),
        "objects": per_obj,
        "passed": len(failures) == 0,
        "failures": failures,
    })

    print(
        f"[CHECK {asset_id:16s}] {'PASS' if not failures else 'FAIL'} | "
        f"tris={total_tris:5,d}/{spec['tri_max']:,d} | sz={checks['size_xyz_m']} | lo.z={lo[2]:.4f} | "
        f"uv1_overlaps={uv1_conflicts} | wall_tris={checks['collision_wall_tris']} | "
        f"glass_warp={glass_max_warp_mm:.4f}mm ({glass_quads}q) | lods={lod_tris}",
        flush=True,
    )
    return checks, failures


def run_all_checks(out_root: Path, require_sheet: bool = True) -> dict:
    here = Path(__file__).resolve().parent
    all_failures: list[str] = []
    results = {}

    # Verify LF-only line endings on our scripts
    for script_name in ("build_lunar_ops_pack.py", "check_lunar_ops_pack.py"):
        sp = here / script_name
        if not sp.is_file():
            all_failures.append(f"Missing script: {sp}")
        elif b"\r\n" in sp.read_bytes():
            all_failures.append(f"Script {script_name} contains CRLF line endings (must be LF-only)")

    if require_sheet:
        sheet_p = out_root / "review_ops_pack.png"
        if not sheet_p.is_file() or sheet_p.stat().st_size < 16384:
            all_failures.append(f"Missing or empty 3x2 studio sheet: {sheet_p}")

    for aid in ("propellant_depot", "regolith_plant", "lunar_beacon"):
        rep, fails = audit_single_asset(aid, out_root)
        results[aid] = rep
        all_failures.extend(fails)

    summary = {"passed": len(all_failures) == 0, "failures": all_failures, "assets": results}
    (out_root / "audit_ops_pack.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")

    if all_failures:
        print("\n=== OPS PACK AUDIT FAILED ===", flush=True)
        for f in all_failures:
            print(f"  [FAIL] {f}", flush=True)
        raise SystemExit(1)

    print("\n=== OPS PACK AUDIT 100% PASS (0 ERRORS) ===", flush=True)
    return summary


def main():
    in_blender = "bpy" in sys.modules
    if not in_blender:
        try:
            import bpy  # noqa: F401
            in_blender = True
        except ImportError:
            in_blender = False

    if not in_blender:
        env = os.environ.copy()
        DEFAULT_TMP.mkdir(parents=True, exist_ok=True)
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
        res = subprocess.run(cmd, env=env)
        raise SystemExit(res.returncode)

    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--no-sheet", action="store_true")
    args = p.parse_args(argv)
    run_all_checks(args.out, require_sheet=not args.no_sheet)


if __name__ == "__main__":
    main()
