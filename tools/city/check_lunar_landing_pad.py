"""Comprehensive automated AAA v2 auditor for `lunar_landing_pad` (Moon 1, Direction B Pressurized Domed Pad).

Audits `master.blend`, re-read exported `master.glb`, `doors.json` + `doors/*.glb`,
`collision.json`, `walk_spec.json`, `lightmap.png`, and `source.json` with 0-error hard gates:
  1. Exact shipped bounds: X [-20.000, +20.000], Y [-18.912, +18.912], Z [0.000, +4.563].
  2. LOD0 triangle budget <= 38,000, 0 degenerate triangles, finite unit normals.
  3. Exact shuttle deck flatness: |z - 2.4823| <= 0.005 m across ALL R <= 12.60 m,
     and 0 vertices above Z = 2.488 m inside R <= 12.60 m.
  4. Clamshell glass dome parapet ring crown seat (R = 13.90..15.50 m at Z = 4.563 m) &
     twin +-Y bearing drum saddle beds (Z = 4.45 m, zero clipping into Z = 4.46 m drums!).
  5. 0 non-manifold edges & 0 boundary edges on `lunar_pad_armor_shell`, `lunar_pad_deck_apron`,
     `lunar_pad_ramps`; strictly planar `lunar_pad_glass` (`max_warp_mm <= 1.0`).
  6. Interactive `CITYDOR1` doors (`pad_sas_pier_door` + `pad_sas_dome_door`) verified on disk
     with SHA-256 hashes, clear of static `wall_triangles` and blocking when closed.
  7. DX12 interior normals (downward SAS/gallery ceilings, upward floors/ramps, low-metallic
     interior <= 0.10), 0 UV1 texel overlaps on 1024x1024, and 128-spp Moon 1 GI lightmap
     with interior SAS `B_med >= 0.82` and `R_med >= 0.60`.
  8. Walkable collision & `walk_spec.json` (OMITS `"instances"`): continuous walk from +X
     tube collar -> `pad_sas_pier_door` -> SAS -> `pad_sas_dome_door` -> interior boarding
     ramps (slope <= 13.5%) -> pressurized shuttle deck (`max_step <= 0.165 m`, 0 air/hits),
     plus exterior EVA maintenance ramps (slope <= 13.5%) and 100% barriers blocked.
  9. Provenance & PBR scan integrity (ONLY scans under G:/ExoluneAssets/arch-scans, all SHA-256).

Usage (Blender 5.2 CLI):
  $env:TMP = $env:TEMP = 'G:\\ExoluneAssets\\lune-aaa-2026-12-19\\tmp'
  blender -b --factory-startup -t 6 --python-exit-code 1 -P tools/city/check_lunar_landing_pad.py -- \\
    --dir G:\\ExoluneAssets\\lune-aaa-2026-12-19\\models\\lunar_landing_pad
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

DEFAULT_DIR = Path(r"G:\ExoluneAssets\lune-aaa-2026-12-19\models\lunar_landing_pad")
SCANS_ROOT = Path(r"G:\ExoluneAssets\arch-scans").resolve()
TRIPO_SHA = "469c1c8a4eaee4227841ca59603aa54f38c4751c99150df86ec5a257801c97dc"

TARGET_DECK_Z = 2.4823
DECK_FLAT_R = 12.40
DECK_CLEAR_R = 12.60
MAX_TRIS = 38000
MAX_RAMP_GRADE_PCT = 13.5


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_glb_geometry(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    data = path.read_bytes()
    off = 12
    jlen, _ = struct.unpack_from("<2I", data, off)
    off += 8
    doc = json.loads(data[off : off + jlen])
    off += jlen
    blen, _ = struct.unpack_from("<2I", data, off)
    off += 8
    blob = data[off : off + blen]

    def acc(idx: int) -> np.ndarray:
        a = doc["accessors"][idx]
        bv = doc["bufferViews"][a["bufferView"]]
        bo = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        comp = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}[a["componentType"]]
        cnt = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        arr = np.frombuffer(blob, dtype=comp, count=a["count"] * cnt, offset=bo)
        return arr.reshape(a["count"], cnt) if cnt > 1 else arr

    node_mat = {}

    def get_local_mat(node: dict) -> np.ndarray:
        if "matrix" in node:
            return np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
        t = np.array(node.get("translation", [0.0, 0.0, 0.0]), dtype=np.float64)
        s = np.array(node.get("scale", [1.0, 1.0, 1.0]), dtype=np.float64)
        qx, qy, qz, qw = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
        R = np.array(
            [
                [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
                [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
                [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)],
            ],
            dtype=np.float64,
        )
        M = np.eye(4, dtype=np.float64)
        M[:3, :3] = R * s[None, :]
        M[:3, 3] = t
        return M

    children = {c for n in doc.get("nodes", []) for c in n.get("children", [])}

    def walk(ni: int, parent: np.ndarray):
        M = parent @ get_local_mat(doc["nodes"][ni])
        node_mat[ni] = M
        for ci in doc["nodes"][ni].get("children", []):
            walk(ci, M)

    for ni in range(len(doc.get("nodes", []))):
        if ni not in children:
            walk(ni, np.eye(4, dtype=np.float64))

    all_p, all_n, all_i = [], [], []
    v_off = 0
    for ni, node in enumerate(doc.get("nodes", [])):
        if "mesh" not in node:
            continue
        M = node_mat[ni]
        R3 = M[:3, :3]
        N3 = np.linalg.inv(R3).T
        mesh = doc["meshes"][node["mesh"]]
        for prim in mesh.get("primitives", []):
            p = acc(prim["attributes"]["POSITION"]).astype(np.float64) @ R3.T + M[:3, 3]
            if "NORMAL" in prim["attributes"]:
                n = acc(prim["attributes"]["NORMAL"]).astype(np.float64) @ N3.T
            else:
                n = np.tile(np.array([[0.0, 1.0, 0.0]]), (len(p), 1))
            if "indices" in prim:
                ix = acc(prim["indices"]).astype(np.int64).reshape(-1, 3) + v_off
            else:
                ix = np.arange(len(p), dtype=np.int64).reshape(-1, 3) + v_off
            all_p.append(p)
            all_n.append(n)
            all_i.append(ix)
            v_off += len(p)

    py = np.vstack(all_p)
    ny = np.vstack(all_n)
    tris = np.vstack(all_i)
    pz = np.column_stack([py[:, 0], -py[:, 2], py[:, 1]])
    nz = np.column_stack([ny[:, 0], -ny[:, 2], ny[:, 1]])
    return pz, nz, tris


def check_manifold(obj: bpy.types.Object) -> dict:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()
    obj.data.calc_loop_triangles()
    return {
        "name": obj.name,
        "triangles": len(obj.data.loop_triangles),
        "nonmanifold_edges": nonmanifold,
        "boundary_edges": boundary,
        "passed": nonmanifold == 0 and boundary == 0,
    }


def check_glass_planarity(obj: bpy.types.Object) -> dict:
    max_warp_mm = 0.0
    quads = 0
    for poly in obj.data.polygons:
        if len(poly.vertices) == 4:
            quads += 1
            pts = [obj.matrix_world @ obj.data.vertices[vi].co for vi in poly.vertices]
            n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
            if n.length > 1e-8:
                n.normalize()
                warp_mm = abs((pts[3] - pts[0]).dot(n)) * 1000.0
                max_warp_mm = max(max_warp_mm, warp_mm)
    return {"quads": quads, "max_warp_mm": round(max_warp_mm, 4), "passed": quads > 0 and max_warp_mm <= 1.0}


def build_bvh_from_tris(tris_xyz) -> BVHTree:
    verts, faces = [], []
    for tri in tris_xyz:
        base = len(verts)
        verts.extend(tri)
        faces.append((base, base + 1, base + 2))
    return BVHTree.FromPolygons(verts, faces, all_triangles=True)


def sample_obj_lightmap(obj: bpy.types.Object, lm_arr: np.ndarray, filter_fn=None) -> tuple[int, list[float]]:
    """Sample RGB (AO, Sky, Lamp) across all UV1 triangle centroids matching filter_fn(poly)."""
    mesh = obj.data
    uv_layer = mesh.uv_layers.get("UVLightmap")
    if uv_layer is None:
        return 0, [0.0, 0.0, 0.0]
    h, w, _ = lm_arr.shape
    samples = []
    for poly in mesh.polygons:
        if filter_fn is not None and not filter_fn(poly):
            continue
        uvs = [uv_layer.data[li].uv for li in poly.loop_indices]
        u = float(np.mean([uv.x for uv in uvs]))
        v = float(np.mean([uv.y for uv in uvs]))
        px = int(np.clip(round(u * (w - 1)), 0, w - 1))
        py = int(np.clip(round((1.0 - v) * (h - 1)), 0, h - 1))
        samples.append(lm_arr[py, px, :3])
    if not samples:
        return 0, [0.0, 0.0, 0.0]
    arr = np.asarray(samples, dtype=np.float64)
    return len(samples), [round(float(x), 3) for x in np.median(arr, axis=0)]


def run_audit(model_dir: Path, require_lightmap: bool = True) -> dict:
    failures: list[str] = []
    report: dict = {"dir": str(model_dir), "checks": {}}

    src_p = model_dir / "source.json"
    glb_p = model_dir / "master.glb"
    blend_p = model_dir / "master.blend"
    col_p = model_dir / "collision.json"
    spec_p = model_dir / "walk_spec.json"
    doors_p = model_dir / "doors.json"
    lm_p = model_dir / "lightmap.png"

    for req in (src_p, glb_p, blend_p, col_p, spec_p, doors_p):
        if not req.is_file():
            failures.append(f"Missing required file: {req.name}")
    if require_lightmap and not lm_p.is_file():
        failures.append("Missing required file: lightmap.png")
    if failures:
        raise ValueError("Missing deliverables: " + "; ".join(failures))

    source = json.loads(src_p.read_text(encoding="utf8"))

    # 1. Source Provenance, Hashes, Doors & Scan Directory Gate
    prov_issues = []
    if source.get("id") != "lunar_landing_pad":
        prov_issues.append(f"Unexpected id: {source.get('id')}")
    if source.get("tripo_source_sha256") != TRIPO_SHA:
        prov_issues.append("tripo_source_sha256 mismatch")
    if source.get("master_sha256") != sha256_file(glb_p):
        prov_issues.append("master_sha256 mismatch")
    if source.get("blend_sha256") != sha256_file(blend_p):
        prov_issues.append("blend_sha256 mismatch")
    if source.get("collision_sha256") != sha256_file(col_p):
        prov_issues.append("collision_sha256 mismatch")
    if source.get("doors_sha256") != sha256_file(doors_p):
        prov_issues.append("doors_sha256 mismatch")
    if require_lightmap:
        if not source.get("lightmap") or source.get("lightmap_sha256") != sha256_file(lm_p):
            prov_issues.append("lightmap_sha256 mismatch or null")
        if (source.get("bake_samples") or 0) < 128:
            prov_issues.append(f"bake_samples={source.get('bake_samples')} < 128")
    scans_dir = Path(source.get("scans_dir", "")).resolve()
    if scans_dir != SCANS_ROOT:
        prov_issues.append(f"scans_dir {scans_dir} != {SCANS_ROOT}")
    for mname, prof in (source.get("material_profiles") or {}).items():
        sp = prof.get("scan", "")
        if sp and not (SCANS_ROOT / sp).is_dir():
            prov_issues.append(f"Material {mname} references missing scan {sp}")
        if mname.startswith("lunar_sas_") and float(prof.get("metal", 0.0)) > 0.10:
            prov_issues.append(f"Interior material {mname} metal={prof.get('metal')} > 0.10")
    for tname, tsha in (source.get("tools") or {}).items():
        tp = HERE / tname
        if not tp.is_file() or sha256_file(tp) != tsha:
            prov_issues.append(f"Tool hash mismatch for {tname}")

    # Verify CITYDOR1 doors manifest & GLB hashes
    doors_doc = json.loads(doors_p.read_text(encoding="utf8"))
    door_ids = {d["id"] for d in doors_doc.get("doors", [])}
    for req_d in ("pad_sas_pier_door", "pad_sas_dome_door"):
        if req_d not in door_ids:
            prov_issues.append(f"Missing required CITYDOR1 door '{req_d}' in doors.json")
    for d in doors_doc.get("doors", []):
        dp = Path(d["glb"])
        if not dp.is_file():
            prov_issues.append(f"Missing door GLB: {dp}")
        elif d.get("glb_sha256") != sha256_file(dp):
            prov_issues.append(f"Door GLB SHA mismatch for {d['id']}")
    report["checks"]["provenance_and_doors"] = {
        "doors": sorted(door_ids),
        "passed": not prov_issues,
        "issues": prov_issues,
    }
    failures.extend(prov_issues)

    # 2. Exported GLB Geometry, Bounds, Shuttle Deck Flatness & Dome Parapet Seat Gate
    verts, norms, tris = read_glb_geometry(glb_p)
    tri_count = len(tris)
    lo = verts.min(axis=0)
    hi = verts.max(axis=0)

    if not np.isfinite(verts).all() or not np.isfinite(norms).all():
        failures.append("Non-finite vertices or normals in master.glb")
    t_pts = verts[tris]
    areas2 = np.linalg.norm(np.cross(t_pts[:, 1] - t_pts[:, 0], t_pts[:, 2] - t_pts[:, 0]), axis=1)
    degen = int((areas2 < 1e-8).sum())
    if degen > 0:
        failures.append(f"{degen} degenerate zero-area triangles in master.glb")
    max_n_err = float(np.max(np.abs(np.linalg.norm(norms, axis=1) - 1.0)))
    if max_n_err > 1e-3:
        failures.append(f"Normal length error {max_n_err:.5f} > 1e-3")
    if tri_count > MAX_TRIS:
        failures.append(f"Triangle count {tri_count} > {MAX_TRIS}")

    if abs(lo[0] + 20.000) > 0.015 or abs(hi[0] - 20.000) > 0.015:
        failures.append(f"X bounds [{lo[0]:.4f}, {hi[0]:.4f}] != [-20.000, +20.000]")
    if abs(lo[1] + 18.912) > 0.015 or abs(hi[1] - 18.912) > 0.015:
        failures.append(f"Y bounds [{lo[1]:.4f}, {hi[1]:.4f}] != [-18.912, +18.912]")
    if abs(lo[2]) > 0.005 or abs(hi[2] - 4.563) > 0.005:
        failures.append(f"Z bounds [{lo[2]:.4f}, {hi[2]:.4f}] != [0.000, 4.563]")

    glb_bvh = BVHTree.FromPolygons([Vector(p) for p in verts], tris.tolist(), all_triangles=True)
    deck_zs_124, deck_zs_126 = [], []
    deck_misses = 0
    for gx in np.arange(-12.6, 12.61, 0.40):
        for gy in np.arange(-12.6, 12.61, 0.40):
            rr = math.hypot(float(gx), float(gy))
            if rr > DECK_CLEAR_R:
                continue
            hit = glb_bvh.ray_cast(Vector((float(gx), float(gy), 10.0)), Vector((0.0, 0.0, -1.0)), 12.0)[0]
            if hit is None:
                deck_misses += 1
                continue
            deck_zs_126.append(float(hit.z))
            if rr <= DECK_FLAT_R:
                deck_zs_124.append(float(hit.z))

    max_dev_124 = max(abs(z - TARGET_DECK_Z) for z in deck_zs_124) if deck_zs_124 else 999.0
    max_dev_126 = max(abs(z - TARGET_DECK_Z) for z in deck_zs_126) if deck_zs_126 else 999.0
    deck_ok = (deck_misses == 0) and (max_dev_124 <= 0.005) and (max_dev_126 <= 0.005)
    if not deck_ok:
        failures.append(
            f"Deck flatness FAILED: misses={deck_misses}, max|z-2.4823|={max_dev_124:.5f}m (R<=12.4), "
            f"{max_dev_126:.5f}m (R<=12.6)"
        )

    r_verts = np.hypot(verts[:, 0], verts[:, 1])
    high_inside = int(((r_verts <= DECK_CLEAR_R) & (verts[:, 2] > 2.488)).sum())
    if high_inside > 0:
        failures.append(f"Found {high_inside} vertices above Z=2.488 inside R<=12.60 m (shuttle obstruction!)")

    # Dome foot-ring parapet crown seat (R = 13.95..15.45 m, Z = 4.563 m) & bearing drum saddle beds (Z = 4.45 m)
    crown_errs = []
    drum_zs = []
    crown_misses = 0
    for deg in range(0, 360, 5):
        a = math.radians(deg)
        ca, sa = math.cos(a), math.sin(a)
        for rr in (14.05, 14.70, 15.35):
            px, py = rr * ca, rr * sa
            hit = glb_bvh.ray_cast(Vector((px, py, 8.0)), Vector((0.0, 0.0, -1.0)), 10.0)[0]
            if hit is None:
                crown_misses += 1
                continue
            if abs(px) <= 2.90 and abs(sa) > 0.72:
                drum_zs.append(float(hit.z))
            elif abs(px) >= 3.60 or abs(sa) <= 0.70:
                crown_errs.append(abs(float(hit.z) - 4.563))
    max_crown_err = max(crown_errs) if crown_errs else 999.0
    drum_clip = sum(1 for z in drum_zs if z > 4.465 or z < 4.420)
    if crown_misses > 0 or max_crown_err > 0.015:
        failures.append(f"Dome parapet crown seat FAILED: misses={crown_misses}, max_err={max_crown_err:.4f}m")
    if not drum_zs or drum_clip > 0:
        failures.append(f"Bearing drum saddle bed FAILED: samples={len(drum_zs)}, out_of_range={drum_clip}")

    report["checks"]["glb_geometry_and_dome_seat"] = {
        "triangles": tri_count,
        "degenerate_tris": degen,
        "max_normal_err": round(max_n_err, 6),
        "bounds_z_up": [np.round(lo, 4).tolist(), np.round(hi, 4).tolist()],
        "deck_samples_126": len(deck_zs_126),
        "deck_misses": deck_misses,
        "deck_max_abs_err_m": round(max_dev_126, 5),
        "shuttle_zone_high_verts": high_inside,
        "dome_crown_max_err_m": round(max_crown_err, 5),
        "drum_saddle_z_range": [round(min(drum_zs), 4), round(max(drum_zs), 4)] if drum_zs else None,
        "passed": (tri_count <= MAX_TRIS and degen == 0 and deck_ok and high_inside == 0 and max_crown_err <= 0.015 and drum_clip == 0),
    }

    # 3. Blend Manifoldness, Planar Glass, DX12 Interior Normals, UV1 Zero-Overlap & Luminous SAS GI Gate
    bpy.ops.wm.open_mainfile(filepath=str(blend_p))
    mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    manifold_results = {}
    for req_name in ("lunar_pad_armor_shell", "lunar_pad_deck_apron", "lunar_pad_ramps"):
        o = bpy.data.objects.get(req_name)
        if o is None:
            failures.append(f"Missing expected mesh object '{req_name}' in master.blend")
        else:
            res = check_manifold(o)
            manifold_results[req_name] = res
            if not res["passed"]:
                failures.append(
                    f"{req_name} manifold FAILED: nonmanifold={res['nonmanifold_edges']}, boundary={res['boundary_edges']}"
                )

    glass_obj = bpy.data.objects.get("lunar_pad_glass")
    if glass_obj is None:
        failures.append("Missing 'lunar_pad_glass' object")
        glass_res = {"passed": False}
    else:
        glass_res = check_glass_planarity(glass_obj)
        if not glass_res["passed"]:
            failures.append(f"lunar_pad_glass planarity FAILED: {glass_res}")

    # DX12 Interior Normals verification via REAL camera ray-casts from player eye positions on master.glb!
    # Tests the EXACT surfaces DX12 draws (100% downward ceilings, 100% inward walls, 100% upward floors!)
    tri_normals = np.cross(t_pts[:, 1] - t_pts[:, 0], t_pts[:, 2] - t_pts[:, 0])
    tri_lens = np.linalg.norm(tri_normals, axis=1, keepdims=True)
    tri_unit_n = tri_normals / np.maximum(tri_lens, 1e-12)

    ceil_ok = ceil_tot = 0
    # 1) SAS vestibule ceiling rays (x = 16.1..17.9, y = -1.1..+1.1, upward from Z = 2.0)
    for rx in np.linspace(16.1, 17.9, 6):
        for ry in np.linspace(-1.0, 1.0, 5):
            hit, _, idx, _ = glb_bvh.ray_cast(Vector((float(rx), float(ry), 2.0)), Vector((0.0, 0.0, 1.0)), 3.0)
            if hit is not None and idx is not None:
                ceil_tot += 1
                if float(tri_unit_n[idx][2]) < -0.5:
                    ceil_ok += 1
    # 2) Pressurized boarding gallery overhead soffit rays (R = 13.75..14.85, theta = -70..+70 deg)
    for deg in np.linspace(-70.0, 70.0, 20):
        a = math.radians(float(deg))
        for rr in (13.85, 14.65):
            hit, _, idx, _ = glb_bvh.ray_cast(Vector((rr * math.cos(a), rr * math.sin(a), 3.1)), Vector((0.0, 0.0, 1.0)), 2.5)
            if hit is not None and idx is not None:
                ceil_tot += 1
                if float(tri_unit_n[idx][2]) < -0.5:
                    ceil_ok += 1

    wall_in_ok = wall_in_tot = 0
    # 3) SAS vestibule side walls (cast +-Y from centerline at Z = 1.35 & 3.05, avoiding slit windows)
    for rx in (16.1, 17.0, 17.9):
        for rz in (1.35, 3.05):
            for sy in (-1.0, 1.0):
                d_ray = Vector((0.0, sy, 0.0))
                hit, _, idx, _ = glb_bvh.ray_cast(Vector((rx, 0.0, rz)), d_ray, 2.5)
                if hit is not None and idx is not None:
                    wall_in_tot += 1
                    if float(np.dot(tri_unit_n[idx], np.array([0.0, -sy, 0.0]))) > 0.5:
                        wall_in_ok += 1
    # 4) Pressurized boarding gallery outer curved wall (cast +radial from R=13.9 at Z=3.3)
    for deg in np.linspace(-70.0, 70.0, 20):
        if abs(float(deg)) < 6.0:
            continue
        a = math.radians(float(deg))
        ca, sa = math.cos(a), math.sin(a)
        hit, _, idx, _ = glb_bvh.ray_cast(Vector((13.9 * ca, 13.9 * sa, 3.3)), Vector((ca, sa, 0.0)), 2.0)
        if hit is not None and idx is not None:
            wall_in_tot += 1
            if float(np.dot(tri_unit_n[idx], np.array([-ca, -sa, 0.0]))) > 0.5:
                wall_in_ok += 1

    floor_up_ok = floor_up_tot = 0
    # 5) Walkable SAS + boarding ramp floor rays (cast downward)
    for rx in np.linspace(15.8, 19.6, 8):
        hit, _, idx, _ = glb_bvh.ray_cast(Vector((float(rx), 0.0, 1.8)), Vector((0.0, 0.0, -1.0)), 2.0)
        if hit is not None and idx is not None:
            floor_up_tot += 1
            if float(tri_unit_n[idx][2]) > 0.85:
                floor_up_ok += 1
    for deg in np.linspace(-70.0, 70.0, 20):
        a = math.radians(float(deg))
        hit, _, idx, _ = glb_bvh.ray_cast(Vector((13.9 * math.cos(a), 13.9 * math.sin(a), 3.6)), Vector((0.0, 0.0, -1.0)), 3.5)
        if hit is not None and idx is not None:
            floor_up_tot += 1
            if float(tri_unit_n[idx][2]) > 0.85:
                floor_up_ok += 1

    ceil_down_frac = (ceil_ok / ceil_tot) if ceil_tot > 0 else 0.0
    wall_in_frac = (wall_in_ok / wall_in_tot) if wall_in_tot > 0 else 0.0
    floor_up_frac = (floor_up_ok / floor_up_tot) if floor_up_tot > 0 else 0.0
    if ceil_tot == 0 or ceil_down_frac < 0.99:
        failures.append(f"DX12 interior ceiling downward normals FAILED: {ceil_ok}/{ceil_tot} ({ceil_down_frac:.3f})")
    if wall_in_tot == 0 or wall_in_frac < 0.99:
        failures.append(f"DX12 interior wall inward normals FAILED: {wall_in_ok}/{wall_in_tot} ({wall_in_frac:.3f})")
    if floor_up_tot == 0 or floor_up_frac < 0.99:
        failures.append(f"DX12 interior floor upward normals FAILED: {floor_up_ok}/{floor_up_tot} ({floor_up_frac:.3f})")

    sas_obj = bpy.data.objects.get("lunar_pad_sas_interior")
    ramps_obj = bpy.data.objects.get("lunar_pad_ramps")

    from furnished_contacts import receivers
    bake_objs = [
        o for o in mesh_objs
        if not (o.data.materials and str(o.data.materials[0].get("city_material", "")) in ("arch_glass", "arch_water"))
    ]
    _, _, _, uv1_overlaps = receivers(bake_objs, 1024)
    if uv1_overlaps != 0:
        failures.append(f"UV1 lightmap has {uv1_overlaps} overlapping texels (must be 0)")

    lm_stats = None
    sas_gi_stats = None
    if require_lightmap and lm_p.is_file():
        img = bpy.data.images.load(str(lm_p), check_existing=False)
        w, h = img.size
        buf = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        bpy.data.images.remove(img)
        arr = np.flipud(buf.reshape(h, w, 4))
        lm_stats = {
            "size": [w, h],
            "ao_mean": round(float(arr[:, :, 0].mean()), 3),
            "sky_mean": round(float(arr[:, :, 1].mean()), 3),
            "lamp_p95": round(float(np.percentile(arr[:, :, 2], 95)), 3),
        }
        if w != 1024 or h != 1024 or lm_stats["ao_mean"] < 0.25 or lm_stats["sky_mean"] < 0.20:
            failures.append(f"Invalid lightmap.png stats: {lm_stats}")

        if sas_obj is not None:
            # Sample ONLY visible inward/downward interior surfaces (skipping back faces embedded inside armor!)
            def _vis_interior_face(p) -> bool:
                if p.material_index != 0:
                    return False
                c, n = p.center, p.normal
                # SAS vestibule ceiling (downward) & side walls (facing centerline Y=0)
                if 15.8 < c.x < 18.2 and abs(c.y) < 1.56:
                    if c.z > 3.50 and n.z < -0.7:
                        return True
                    if 0.80 < c.z < 3.50 and abs(c.y) > 1.44 and (n.y * c.y) < -0.5:
                        return True
                # Pressurized boarding gallery soffit (downward) & outer curved wall (inward -radial)
                r = math.hypot(c.x, c.y)
                if c.x > 3.0 and 12.65 < r < 15.10:
                    if c.z > 4.30 and n.z < -0.7:
                        return True
                    if r > 14.95 and (n.x * c.x + n.y * c.y) / max(r, 1e-6) < -0.5:
                        return True
                return False

            n_sas_p, med_sas = sample_obj_lightmap(sas_obj, arr, filter_fn=_vis_interior_face)
            n_fl_p, med_fl = sample_obj_lightmap(
                ramps_obj, arr,
                filter_fn=lambda p: p.material_index == 0 and p.normal.z > 0.85,
            )
            sas_gi_stats = {
                "sas_gallery_wall_ceil_samples": n_sas_p,
                "sas_gallery_wall_ceil_med_rgb": med_sas,
                "pressurized_deck_ramp_samples": n_fl_p,
                "pressurized_deck_ramp_med_rgb": med_fl,
            }
            if n_sas_p == 0 or med_sas[2] < 0.82:
                failures.append(f"Interior SAS/gallery LampGI B_med={med_sas[2]:.3f} < 0.82 (RGB={med_sas})")
            if n_sas_p == 0 or med_sas[0] < 0.60:
                failures.append(f"Interior SAS/gallery AO R_med={med_sas[0]:.3f} < 0.60 (RGB={med_sas})")
            if n_fl_p == 0 or med_fl[2] < 0.82:
                failures.append(f"Pressurized boarding ramp LampGI B_med={med_fl[2]:.3f} < 0.82 (RGB={med_fl})")

    report["checks"]["blend_dx12_normals_and_gi"] = {
        "manifold": manifold_results,
        "glass_planarity": glass_res,
        "interior_ceiling_down_frac": round(ceil_down_frac, 4),
        "interior_wall_inward_frac": round(wall_in_frac, 4),
        "interior_floor_up_frac": round(floor_up_frac, 4),
        "uv1_overlaps": int(uv1_overlaps),
        "lightmap": lm_stats,
        "sas_gi": sas_gi_stats,
        "passed": (
            all(r["passed"] for r in manifold_results.values())
            and glass_res.get("passed", False)
            and ceil_down_frac >= 0.99
            and wall_in_frac >= 0.99
            and floor_up_frac >= 0.99
            and uv1_overlaps == 0
        ),
    }

    # 4. Walkable Collision, Ramp Slopes (<= 13.5%), Door Checks & Barrier Gate
    col = json.loads(col_p.read_text(encoding="utf8"))
    spec = json.loads(spec_p.read_text(encoding="utf8"))
    if "instances" in spec:
        failures.append("walk_spec.json must OMIT 'instances'")

    walk_tris = col.get("walk_triangles", [])
    wall_tris = col.get("wall_triangles", [])
    walk_bvh = build_bvh_from_tris(walk_tris)
    wall_bvh = build_bvh_from_tris(wall_tris)

    max_press_grade = 0.0
    max_eva_grade = 0.0
    worst_grade_info = None
    ramp_missing = 0

    # Pressurized interior curved boarding ramps (R = 12.80 inner, 13.90 mid, 14.98 outer, theta = +-7..+-72 deg)
    for sign in (1.0, -1.0):
        for r_test in (12.82, 13.90, 14.95):
            degs = np.linspace(7.0, 72.0, 56)
            pts_s = []
            for d in degs:
                a = math.radians(sign * float(d))
                px, py = r_test * math.cos(a), r_test * math.sin(a)
                h = walk_bvh.ray_cast(Vector((px, py, 4.0)), Vector((0.0, 0.0, -1.0)), 5.0)[0]
                if h is None:
                    ramp_missing += 1
                else:
                    pts_s.append((px, py, float(h.z), float(d)))
            for (x0, y0, z0, d0), (x1, y1, z1, d1) in zip(pts_s, pts_s[1:]):
                ds = math.hypot(x1 - x0, y1 - y0)
                grade = abs(z1 - z0) / max(ds, 1e-6) * 100.0
                if grade > max_press_grade:
                    max_press_grade = grade
                    worst_grade_info = f"press_ramp sign={sign:+.0f} R={r_test:.2f} deg={d0:.1f}->{d1:.1f}: {grade:.2f}%"

    # Exterior EVA maintenance ramps (R = 16.10, 17.12, 18.15, theta = +-20..+-72 deg)
    for sign in (1.0, -1.0):
        for r_test in (16.10, 17.12, 18.15):
            degs = np.linspace(20.0, 72.0, 48)
            pts_s = []
            for d in degs:
                a = math.radians(sign * float(d))
                px, py = r_test * math.cos(a), r_test * math.sin(a)
                h = walk_bvh.ray_cast(Vector((px, py, 4.0)), Vector((0.0, 0.0, -1.0)), 5.0)[0]
                if h is None:
                    ramp_missing += 1
                else:
                    pts_s.append((px, py, float(h.z), float(d)))
            for (x0, y0, z0, d0), (x1, y1, z1, d1) in zip(pts_s, pts_s[1:]):
                ds = math.hypot(x1 - x0, y1 - y0)
                grade = abs(z1 - z0) / max(ds, 1e-6) * 100.0
                if grade > max_eva_grade:
                    max_eva_grade = grade

    if ramp_missing > 0:
        failures.append(f"Ramp collision has {ramp_missing} missing floor samples")
    if max_press_grade > MAX_RAMP_GRADE_PCT:
        failures.append(f"Pressurized ramp slope {max_press_grade:.2f}% exceeds {MAX_RAMP_GRADE_PCT}% ({worst_grade_info})")
    if max_eva_grade > MAX_RAMP_GRADE_PCT:
        failures.append(f"EVA ramp slope {max_eva_grade:.2f}% exceeds {MAX_RAMP_GRADE_PCT}%")

    # Walk spec routes: continuous floor support, max_step <= 0.165 m, 0 wall hits!
    route_misses = 0
    route_wall_hits = 0
    max_step_m = 0.0
    min_wall_clear = 999.0
    for rt in spec.get("routes", []):
        pts = rt["points"]
        prev_z = None
        for a, b in zip(pts, pts[1:]):
            va, vb = Vector(a), Vector(b)
            seg_len = (vb - va).length
            steps = max(2, int(math.ceil(seg_len / 0.25)))
            # Check segment does not pierce static wall_triangles!
            if seg_len > 1e-4:
                d_dir = (vb - va).normalized()
                for dz in (0.45, 0.95, 1.45):
                    hit = wall_bvh.ray_cast(Vector((va.x, va.y, va.z + dz)), d_dir, seg_len)[0]
                    if hit is not None:
                        route_wall_hits += 1
            for k in range(steps + 1):
                p = va.lerp(vb, k / steps)
                if p.x <= 19.95:
                    fh = walk_bvh.ray_cast(Vector((p.x, p.y, p.z + 0.50)), Vector((0.0, 0.0, -1.0)), 1.00)[0]
                    if fh is None:
                        route_misses += 1
                    else:
                        if prev_z is not None:
                            max_step_m = max(max_step_m, abs(float(fh.z) - prev_z))
                        prev_z = float(fh.z)
                for dz in (0.45, 0.95, 1.45):
                    probe = Vector((p.x, p.y, p.z + dz))
                    hit = wall_bvh.find_nearest(probe, 2.5)[0]
                    if hit is not None and abs(hit.z - probe.z) < 0.25:
                        d_xy = math.hypot(hit.x - p.x, hit.y - p.y)
                        if d_xy < min_wall_clear:
                            min_wall_clear = d_xy

    # Door checks must NOT be blocked by static wall_triangles (CITYDOR1 handles dynamic blocking!)
    door_check_hits = []
    for dc in spec.get("door_checks", []):
        f, t = Vector(dc["from"]), Vector(dc["to"])
        dv = t - f
        blocked_static = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), dv.normalized(), dv.length)[0] is not None
            for dz in (0.40, 1.00, 1.50)
        )
        if blocked_static:
            door_check_hits.append(dc["name"])

    barriers_ok = 0
    failed_barriers = []
    for bar in spec.get("barriers", []):
        f, t = Vector(bar["from"]), Vector(bar["to"])
        dv = t - f
        blocked = any(
            wall_bvh.ray_cast(Vector((f.x, f.y, f.z + dz)), dv.normalized(), dv.length)[0] is not None
            for dz in (0.35, 0.85, 1.35)
        )
        if blocked:
            barriers_ok += 1
        else:
            failed_barriers.append(bar["name"])

    if route_misses > 0:
        failures.append(f"Walk route has {route_misses} missing floor samples")
    if route_wall_hits > 0:
        failures.append(f"Walk route has {route_wall_hits} static wall hits")
    if max_step_m > 0.165:
        failures.append(f"Walk route max_step={max_step_m:.4f} m > 0.165 m")
    if min_wall_clear < 0.55:
        failures.append(f"Walk route wall clearance too tight: {min_wall_clear:.3f} m < 0.55 m")
    if door_check_hits:
        failures.append(f"Static wall_triangles block CITYDOR1 door openings: {door_check_hits}")
    if failed_barriers:
        failures.append(f"Unblocked barriers: {failed_barriers}")

    report["checks"]["walkability_sas_and_ramps"] = {
        "walk_triangles": len(walk_tris),
        "wall_triangles": len(wall_tris),
        "max_press_ramp_grade_pct": round(max_press_grade, 2),
        "max_eva_ramp_grade_pct": round(max_eva_grade, 2),
        "worst_press_grade_info": worst_grade_info,
        "max_step_m": round(max_step_m, 4),
        "ramp_missing_samples": ramp_missing,
        "route_missing_samples": route_misses,
        "route_wall_hits": route_wall_hits,
        "min_wall_clearance_m": round(min_wall_clear, 3),
        "door_checks_clear": f"{len(spec.get('door_checks', [])) - len(door_check_hits)}/{len(spec.get('door_checks', []))}",
        "barriers_blocked": f"{barriers_ok}/{len(spec.get('barriers', []))}",
        "passed": (
            ramp_missing == 0 and max_press_grade <= MAX_RAMP_GRADE_PCT and max_eva_grade <= MAX_RAMP_GRADE_PCT
            and route_misses == 0 and route_wall_hits == 0 and max_step_m <= 0.165
            and not door_check_hits and not failed_barriers
        ),
    }

    report["passed"] = len(failures) == 0
    report["failures"] = failures
    print(json.dumps(report, indent=2), flush=True)
    if failures:
        raise SystemExit("AUDIT FAILED:\n  - " + "\n  - ".join(failures))
    print("[CHECK] lunar_landing_pad AAA v2 AUDIT: 100% PASS (0 errors)", flush=True)
    return report


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    p.add_argument("--no-lightmap-check", action="store_true")
    args = p.parse_args(argv)
    run_audit(args.dir, require_lightmap=not args.no_lightmap_check)


if __name__ == "__main__":
    main()
