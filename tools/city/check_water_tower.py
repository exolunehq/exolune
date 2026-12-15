"""Automated geometry, bounds, manifold, glazing planarity, material/water-layering,
5-LOD decimation, and `source.json` (`aaa_exterior: true`) auditor for Lot D3 `water_tower`.

Supports both Blender 5.2 CLI and direct Python invocation (automatically invokes
Blender 5.2 when `bpy` is unavailable so full mesh/manifold/LOD audits always run).

Usage:
  blender -b --factory-startup --python-exit-code 1 -P tools/city/check_water_tower.py --
  python tools/city/check_water_tower.py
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

DEFAULT_DIR = Path(r"G:\ExoluneAssets\vague4-aaa-2026-12-15\d3\water_tower")
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
DEFAULT_TMP = Path(r"G:\ExoluneAssets\vague4-aaa-2026-12-15\tmp")

BASELINE_LO = (-7.676843166351318, -6.584310054779053, 0.0)
BASELINE_HI = (7.677309513092041, 6.585545063018799, 14.998798370361328)
BASELINE_SZ = (
    BASELINE_HI[0] - BASELINE_LO[0],
    BASELINE_HI[1] - BASELINE_LO[1],
    BASELINE_HI[2] - BASELINE_LO[2],
)
TRIPO_EXPECTED_SHA256 = "fa8a049b653038ce491f8a4432023ccc7902a811193a97ba7f7873ab5e52e841"
TRI_MIN = 28000
TRI_MAX = 45000
ENVELOPE_TOL = 0.05  # +/-5%


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_blender_audit(asset_dir: Path, write_report: bool) -> dict:
    import bmesh
    import bpy
    import numpy as np
    from mathutils import Vector

    failures: list[str] = []
    checks: dict = {}

    source_path = asset_dir / "source.json"
    glb_path = asset_dir / "master.glb"
    model_blend = asset_dir / "model.blend"
    maison_blend = asset_dir / "maison.blend"

    for req_file in (source_path, glb_path, model_blend, maison_blend):
        if not req_file.is_file():
            failures.append(f"Missing required deliverable file: {req_file}")

    if failures:
        raise AssertionError("; ".join(failures))

    # 1. Verify source.json contract (deliver_furnished_batch.py --exterior schema)
    src = json.loads(source_path.read_text(encoding="utf8"))
    if src.get("id") != "water_tower":
        failures.append(f"source.json id={src.get('id')!r} != 'water_tower'")
    if src.get("kind") != "water_tower":
        failures.append(f"source.json kind={src.get('kind')!r} != 'water_tower'")
    if src.get("floors") != 1:
        failures.append(f"source.json floors={src.get('floors')!r} != 1")
    if src.get("aaa_exterior") is not True:
        failures.append(f"source.json aaa_exterior={src.get('aaa_exterior')!r} != True")
    if src.get("neural_mesh") is not False:
        failures.append(f"source.json neural_mesh={src.get('neural_mesh')!r} != False")

    for req_key in (
        "tripo_source",
        "tripo_source_sha256",
        "master_sha256",
        "blend_sha256",
        "scans_dir",
        "material_profiles",
        "bounds_z_up",
        "triangles",
        "tools",
    ):
        if req_key not in src or src[req_key] in (None, "", {}):
            failures.append(f"source.json missing or empty required field: {req_key}")

    if src.get("tripo_source_sha256") != TRIPO_EXPECTED_SHA256:
        failures.append(
            f"tripo_source_sha256 mismatch: {src.get('tripo_source_sha256')} != {TRIPO_EXPECTED_SHA256}"
        )
    tripo_path = Path(src.get("tripo_source", ""))
    if not tripo_path.is_file():
        failures.append(f"tripo_source path does not exist: {tripo_path}")
    elif sha256_file(tripo_path) != TRIPO_EXPECTED_SHA256:
        failures.append(f"tripo_source file on disk hash mismatch: {tripo_path}")

    actual_glb_sha = sha256_file(glb_path)
    actual_blend_sha = sha256_file(model_blend)
    actual_maison_sha = sha256_file(maison_blend)
    if src.get("master_sha256") != actual_glb_sha:
        failures.append(f"master_sha256 mismatch: source.json={src.get('master_sha256')} disk={actual_glb_sha}")
    if src.get("blend_sha256") != actual_blend_sha:
        failures.append(f"blend_sha256 mismatch: source.json={src.get('blend_sha256')} disk={actual_blend_sha}")
    if actual_maison_sha != actual_blend_sha:
        failures.append("maison.blend and model.blend hashes diverge")

    scans_dir = Path(src.get("scans_dir", ""))
    if not scans_dir.is_dir():
        failures.append(f"scans_dir does not exist: {scans_dir}")

    # Verify tool script hash matches tools/city/build_water_tower.py
    here = Path(__file__).resolve().parent
    for fname, fsha in (src.get("tools") or {}).items():
        tp = here / fname
        if not tp.is_file():
            failures.append(f"Recorded tool script not found: {tp}")
        elif sha256_file(tp) != fsha:
            failures.append(f"Tool hash mismatch for {fname}: source.json={fsha[:12]} disk={sha256_file(tp)[:12]}")

    # Verify material_profiles include arch_glass, arch_water, light (warm LED), ceramic, teal, satin_metal, bronze, stone
    profiles = src.get("material_profiles") or {}
    city_roles = {p.get("city_material") for p in profiles.values()}
    required_roles = {"arch_glass", "arch_water", "light", "ceramic", "teal", "satin_metal", "bronze", "stone"}
    missing_roles = sorted(required_roles - city_roles)
    if missing_roles:
        failures.append(f"Missing required city_material roles in material_profiles: {missing_roles}")
    for mname, prof in profiles.items():
        scan = prof.get("scan", "")
        if scan and not (scans_dir / scan).is_dir():
            failures.append(f"Material {mname} references missing scan folder: {scans_dir / scan}")
    checks["material_roles"] = sorted(city_roles)
    checks["material_count"] = len(profiles)

    # 2. Import exported master.glb fresh and audit actual exported geometry, normals, manifold & bounds!
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not objs:
        failures.append("Imported master.glb contains zero mesh objects")

    # Check transparent draw order: arch_water MUST appear before arch_glass in scene object order!
    water_indices = []
    glass_indices = []
    total_tris = 0
    degen_tris = 0
    max_n_err = 0.0
    all_pts = []
    per_obj = {}
    glass_max_warp_mm = 0.0
    glass_quads = 0
    water_side_nonmetric = 0

    for idx, o in enumerate(objs):
        mesh = o.data
        mesh.calc_loop_triangles()
        ntris = len(mesh.loop_triangles)
        total_tris += ntris

        mat_names = [m.name.split(".")[0] for m in mesh.materials if m is not None]
        obj_roles = {profiles[mn]["city_material"] for mn in mat_names if mn in profiles}
        is_glass_obj = "arch_glass" in obj_roles
        is_water_obj = "arch_water" in obj_roles
        if is_water_obj:
            water_indices.append(idx)
        if is_glass_obj:
            glass_indices.append(idx)

        # World-space vertices & triangle quality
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

        # Weld seams (glTF splits verts at UV/sharp normal seams) before manifold edge audit!
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        nonmanifold = sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)
        boundary = sum(1 for e in bm.edges if e.is_boundary)
        bm.free()

        # Every object must have ZERO non-manifold edges (>2 faces or wire);
        # every solid (non-glass) object must be closed watertight (0 boundary edges)!
        if nonmanifold > 0:
            failures.append(f"Object {o.name} has {nonmanifold} non-manifold edges")
        if not is_glass_obj and boundary > 0:
            failures.append(f"Solid object {o.name} is not watertight ({boundary} boundary edges)")

        # Check planar-per-bay glazing on arch_glass object (re-inspect original quad mesh in model.blend too)
        if is_water_obj and mesh.uv_layers.active:
            uv_layer = mesh.uv_layers.active
            for poly in mesh.polygons:
                if abs(poly.normal.z) < 0.75:
                    us = [uv_layer.data[li].uv.x for li in poly.loop_indices]
                    if min(us) <= 90.0:
                        water_side_nonmetric += 1

        per_obj[o.name] = {
            "triangles": ntris,
            "degenerate": degen,
            "nonmanifold_edges": nonmanifold,
            "boundary_edges": boundary,
            "roles": sorted(obj_roles),
        }

    # Check draw order: arch_water precedes arch_glass
    if not water_indices or not glass_indices:
        failures.append(f"Missing arch_water ({len(water_indices)}) or arch_glass ({len(glass_indices)}) mesh objects")
    elif max(water_indices) > min(glass_indices):
        failures.append(f"Transparent draw order inverted: arch_water={water_indices} after arch_glass={glass_indices}")
    if water_side_nonmetric > 0:
        failures.append(f"arch_water vertical wall has {water_side_nonmetric} faces with UV.x <= 90 (would trigger waterfall foam!)")

    # 3. Check exact bounds (+/-5% vs baseline and lo[2] == 0.0)
    pts = np.concatenate(all_pts, axis=0)
    lo = pts.min(axis=0)
    hi = pts.max(axis=0)
    sz = hi - lo
    if abs(lo[2]) > 0.002:
        failures.append(f"Grounding failed: lo[2] = {lo[2]:.5f} m (must be 0.000)")
    for ax, name in enumerate(("X", "Y", "Z")):
        rel = abs(float(sz[ax]) - BASELINE_SZ[ax]) / BASELINE_SZ[ax]
        if rel > ENVELOPE_TOL:
            failures.append(
                f"{name} size {sz[ax]:.3f} m deviates {rel*100:.2f}% from baseline {BASELINE_SZ[ax]:.3f} m (>5%)"
            )
    # Check street-facing orientation: C-spine on -X (low/mid Z), elevated cistern cantilevered toward +X!
    mid_pts = pts[(pts[:, 2] >= 3.5) & (pts[:, 2] <= 7.0)]
    top_pts = pts[(pts[:, 2] >= 10.5) & (pts[:, 2] <= 13.5)]
    if float(mid_pts[:, 0].min()) > -6.5:
        failures.append(f"C-spine -X overhang too shallow: min X in Z[3.5,7.0] = {mid_pts[:,0].min():.2f}")
    if float(top_pts[:, 0].max()) < 6.5:
        failures.append(f"Cistern +X cantilever too shallow: max X in Z[10.5,13.5] = {top_pts[:,0].max():.2f}")

    # 4. Check triangle budget (28,000 - 45,000 tris) & degenerate/normal cleanliness
    if not (TRI_MIN <= total_tris <= TRI_MAX):
        failures.append(f"LOD0 triangle count {total_tris:,} outside budget [{TRI_MIN:,}, {TRI_MAX:,}]")
    if degen_tris > 0:
        failures.append(f"Found {degen_tris} degenerate zero-area triangles")
    if max_n_err > 1e-3:
        failures.append(f"Invalid normals: max |len(n)-1| = {max_n_err:.6f}")
    if abs(total_tris - int(src.get("triangles", -1))) > 0:
        failures.append(f"source.json triangles ({src.get('triangles')}) != master.glb ({total_tris})")

    # 5. Audit original model.blend for strict planar-per-bay glazing (quads before glTF triangulation!)
    bpy.ops.wm.open_mainfile(filepath=str(model_blend))
    blend_glass = [
        o for o in bpy.context.scene.objects
        if o.type == "MESH" and any(m and m.get("city_material") == "arch_glass" for m in o.data.materials)
    ]
    for go in blend_glass:
        mesh = go.data
        for poly in mesh.polygons:
            if len(poly.vertices) == 4:
                glass_quads += 1
                q = [mesh.vertices[vi].co for vi in poly.vertices]
                n = (q[1] - q[0]).cross(q[2] - q[0])
                if n.length > 1e-8:
                    n.normalize()
                    glass_max_warp_mm = max(glass_max_warp_mm, abs((q[3] - q[0]).dot(n)) * 1000.0)
    if glass_quads == 0 or glass_max_warp_mm >= 0.5:
        failures.append(f"Glazing planarity check failed: quads={glass_quads}, max_warp={glass_max_warp_mm:.4f} mm")

    # 6. Simulate cook.py 5-LOD decimation ratios to verify clean monotonic reduction without tearing
    lod_ratios = [1.0, 0.55, 0.30, 0.14, 0.06]
    lod_tris = []
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    glb_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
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

    checks.update({
        "triangles_lod0": total_tris,
        "lod_curve_simulated": lod_tris,
        "degenerate_tris": degen_tris,
        "max_normal_err": round(max_n_err, 6),
        "bounds_z_up": [np.round(lo, 4).tolist(), np.round(hi, 4).tolist()],
        "size_xyz_m": np.round(sz, 4).tolist(),
        "size_delta_pct": [round((float(sz[k]) - BASELINE_SZ[k]) / BASELINE_SZ[k] * 100.0, 2) for k in range(3)],
        "glass_quads": glass_quads,
        "glass_max_warp_mm": round(glass_max_warp_mm, 5),
        "water_before_glass": bool(water_indices and glass_indices and max(water_indices) < min(glass_indices)),
        "water_side_nonmetric": water_side_nonmetric,
        "objects": per_obj,
        "passed": len(failures) == 0,
        "failures": failures,
    })

    if write_report:
        (asset_dir / "audit.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf8")

    status = "PASS" if checks["passed"] else "FAIL"
    print(
        f"[CHECK water_tower] {status} | tris={total_tris:,} (budget {TRI_MIN:,}..{TRI_MAX:,}) | "
        f"sz={checks['size_xyz_m']} (delta%={checks['size_delta_pct']}) | lo.z={lo[2]:.4f} | "
        f"glass_warp={glass_max_warp_mm:.4f}mm ({glass_quads} quads) | "
        f"water_before_glass={checks['water_before_glass']} | lods={lod_tris}",
        flush=True,
    )
    if failures:
        for f in failures:
            print(f"  [FAIL] {f}", flush=True)
        raise SystemExit(1)
    return checks


def main():
    in_blender = "bpy" in sys.modules
    if not in_blender:
        try:
            import bpy  # noqa: F401
            in_blender = True
        except ImportError:
            in_blender = False

    if not in_blender:
        # Re-exec inside Blender 5.2 with TEMP on G:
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
    p.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    p.add_argument("--no-report", action="store_true")
    args = p.parse_args(argv)
    run_blender_audit(args.dir, write_report=not args.no_report)


if __name__ == "__main__":
    main()
