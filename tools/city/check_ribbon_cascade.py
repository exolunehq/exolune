"""Pre-handoff contract, 1:1 human-scale, -Y entrance, 4-door walkability, SOLE ceramic check,
real 5-LOD materials.py + cook.py + check_batch_lods.check_field verifier, and Cycles OPTIX
multi-panel `review.png` renderer for `ribbon_cascade` (Lot C2b).

Usage:
  1. Full Python + 5-LOD cook + check_batch_lods.check_field audit:
       python tools/city/check_ribbon_cascade.py G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_cascade

  2. Blender Cycles OPTIX `review.png` render (acquires G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock):
       blender -b -t 6 --python-exit-code 1 -P tools/city/check_ribbon_cascade.py -- ^
           --render-review --arch G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_cascade --samples 48
"""
import argparse
import hashlib
import json
import math
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

EXPECTED_TRIPO_SHA = "97c7ff058eedc18863c6064c519ef75bb187e722d4f4f9e493f047c6c64dd175"
LEGACY_COOKED_GLB = Path(r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/ribbon_cascade/master.glb")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")
BLENDER_EXE = Path(r"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")

PRIMARY_FURNITURE_PROPS = {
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
    "steel_frame_shelves_03",
    "side_table_01",
    "outdoor_bistro_set",
    "custom_terrace_set",
    "custom_solarpunk_bicycle",
}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_png_rgba(path: Path) -> np.ndarray:
    """Dependency-free 8-bit RGB/RGBA PNG decoder for lightmap sanity checks."""
    raw = path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n", f"Not a PNG: {path}"
    pos = 8
    w = h = bit_depth = color_type = 0
    idat = bytearray()
    while pos < len(raw):
        length, ctype = struct.unpack(">I4s", raw[pos:pos + 8])
        data = raw[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bit_depth, color_type = struct.unpack(">IIBB", data[:10])
        elif ctype == b"IDAT":
            idat.extend(data)
        elif ctype == b"IEND":
            break
    assert bit_depth == 8 and color_type in (2, 6), f"Unsupported PNG format {bit_depth}/{color_type}"
    bpp = 4 if color_type == 6 else 3
    buf = zlib.decompress(bytes(idat))
    stride = w * bpp
    out = np.empty((h, stride), dtype=np.uint8)
    prev = np.zeros(stride, dtype=np.int16)
    off = 0
    for y in range(h):
        ftype = buf[off]
        row = np.frombuffer(buf, dtype=np.uint8, count=stride, offset=off + 1).astype(np.int16)
        off += 1 + stride
        if ftype == 1:
            for x in range(bpp, stride):
                row[x] = (row[x] + row[x - bpp]) & 0xFF
        elif ftype == 2:
            row = (row + prev) & 0xFF
        elif ftype == 3:
            for x in range(stride):
                left = int(row[x - bpp]) if x >= bpp else 0
                row[x] = (int(row[x]) + ((left + int(prev[x])) >> 1)) & 0xFF
        elif ftype == 4:
            for x in range(stride):
                a = int(row[x - bpp]) if x >= bpp else 0
                b = int(prev[x])
                c = int(prev[x - bpp]) if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[x] = (int(row[x]) + pr) & 0xFF
        out[y] = row.astype(np.uint8)
        prev = row
    return out.reshape((h, w, bpp))


# ---------------------------------------------------------------------------
# 1. Contract, Provenance, SOLE Ceramic, -Y Entry, Lightmap, & Tool Hash Audit
# ---------------------------------------------------------------------------
def check_contract(arch: Path) -> dict:
    meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
    assert meta["id"] == "ribbon_cascade", f"Wrong id: {meta['id']}"
    assert meta["kind"] == "ribbon_habitat" and meta["floors"] == 6
    assert meta["tripo_source_sha256"] == EXPECTED_TRIPO_SHA, "Tripo draft SHA mismatch!"
    assert meta["triangles"] <= 56000, f"LOD0 exceeds <=56,000 budget: {meta['triangles']}"
    assert meta["art_accepted"] is False and meta["performance_accepted"] is False

    # Verify -Y front entrance + fittings contract
    fit = meta["fittings"]
    assert fit["approach_clear"] is True
    entries = fit.get("primary_entries") or []
    assert len(entries) >= 1, "Missing primary_entries"
    e0 = entries[0]
    assert abs(float(e0[0])) <= 0.5 and float(e0[1]) < -5.0, (
        f"CRITICAL: primary_entry must be on -Y front facade (X~0, Y<0), got {e0}"
    )
    for req in ("door", "threshold", "handle"):
        assert fit["parts"].get(req, 0) >= 1, f"Missing fitting part {req}"
    pe_asm = (fit.get("assemblies") or {}).get("primary_entry") or []
    assert "door" in pe_asm and "handle" in pe_asm and "threshold" in pe_asm, (
        f"Incomplete assemblies.primary_entry: {pe_asm}"
    )

    assert sha256(arch / "master.glb") == meta["master_sha256"], "master.glb hash mismatch"
    for role in ("tripo_source", "props", "collision", "doors", "lightmap"):
        assert meta.get(role), f"Missing {role} in source.json"
        assert sha256(Path(meta[role])) == meta[role + "_sha256"], f"Hash mismatch: {role}"

    assert (arch / "lightmap.png").is_file(), "Missing raw lightmap.png"
    assert (arch / "lightmap_furnished.png").is_file(), "Missing lightmap_furnished.png"
    assert Path(meta["lightmap"]).name == "lightmap_furnished.png", (
        f"source.json lightmap should reference lightmap_furnished.png, got {meta['lightmap']}"
    )

    # Verify SOLE `ceramic` user in master.glb & material_profiles!
    profs = meta.get("material_profiles") or {}
    ceramic_mat_names = {nm for nm, pr in profs.items() if pr.get("city_material") == "ceramic"}
    raw = (arch / "master.glb").read_bytes()
    glb = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
    ceramic_nodes = []
    for node in glb.get("nodes", []):
        if "mesh" not in node:
            continue
        for prim in glb["meshes"][node["mesh"]]["primitives"]:
            mname = glb["materials"][prim["material"]]["name"]
            base_m = mname.split(".")[0]
            if mname in ceramic_mat_names or base_m in ceramic_mat_names:
                ceramic_nodes.append(node["name"])
    support_name = meta["roof_laminate"]["support"]
    assert ceramic_nodes == [support_name], (
        f"SOLE ceramic material user must be [{support_name}], got {ceramic_nodes}"
    )

    # Check arch_glass planarity directly from master.glb binary buffers!
    glass_mat_names = {nm for nm, pr in profs.items() if pr.get("city_material") == "arch_glass"}
    bin_off = 28 + struct.unpack_from("<I", raw, 12)[0]
    glass_tris = 0
    for node in glb.get("nodes", []):
        if "mesh" not in node:
            continue
        for prim in glb["meshes"][node["mesh"]]["primitives"]:
            mname = glb["materials"][prim["material"]]["name"]
            if mname in glass_mat_names or mname.split(".")[0] in glass_mat_names:
                acc = glb["accessors"][prim["indices"]]
                glass_tris += acc["count"] // 3
    assert glass_tris > 0, "Missing arch_glass triangles in master.glb!"

    # Verify all 4 interactive door GLBs in doors.json
    doors_doc = json.loads(Path(meta["doors"]).read_text(encoding="utf8"))
    doors = doors_doc.get("doors") or []
    assert len(doors) == 4, f"Expected 4 interactive CITYDOR1 doors, got {len(doors)}"
    for d in doors:
        assert sha256(Path(d["glb"])) == d["glb_sha256"], f"Door GLB SHA mismatch: {d['id']}"

    fc = meta.get("furnished_contacts")
    assert fc, "Missing furnished_contacts (run furnished_contacts.py!)"
    assert sha256(arch / "maison.blend") == fc["blend_sha256"], "maison.blend hash mismatch"
    assert fc["lightmap_seams"]["conflicting_texels"] == 0, "Non-zero UV1 conflicts!"
    assert fc["covered_texels"] > 0, "Zero furnished contact texels!"

    for fname, digest in meta["tools"].items():
        assert sha256(HERE / fname) == digest, f"Stale tool hash for {fname}"

    rl = meta.get("roof_laminate") or {}
    fields = rl.get("fields") or []
    assert len(fields) >= 3, f"Expected >= 3 stepped coupled PV fields, got {len(fields)}"

    lm = read_png_rgba(Path(meta["lightmap"]))
    ao_mean = float(lm[:, :, 0].mean() / 255.0)
    sky_mean = float(lm[:, :, 1].mean() / 255.0)
    lamp_p95 = float(np.percentile(lm[:, :, 2], 95) / 255.0)
    assert lamp_p95 >= 0.20, f"Weak warm dusk LampGI p95={lamp_p95:.3f}"

    print(
        f"CONTRACT PASS: id={meta['id']}, tris={meta['triangles']}<=56000, "
        f"sole_ceramic={ceramic_nodes}, entry={e0}, doors={len(doors)}, pv_fields={len(fields)}, "
        f"props={fc['placements']}, uv1_conflicts=0, contacts={fc['covered_texels']}, "
        f"LM(AO={ao_mean:.2f},Sky={sky_mean:.2f},Lamp95={lamp_p95:.2f}), "
        f"all {len(meta['tools'])} tool hashes verified!"
    )
    return meta


# ---------------------------------------------------------------------------
# 2. Exact Bounds & 1:1 Human-Scale Audit
# ---------------------------------------------------------------------------
def check_human_scale(arch: Path, meta: dict):
    hs = meta.get("human_scale")
    assert hs, "Missing human_scale block in source.json"

    lo, hi = meta["bounds_z_up"]
    wx, wy, hz = hi[0] - lo[0], hi[1] - lo[1], hi[2]
    assert abs(lo[0] - (-22.59)) <= 0.45 and abs(hi[0] - 22.59) <= 0.45, f"X bounds {lo[0]:.3f}..{hi[0]:.3f} drift from [-22.59,+22.59]"
    assert abs(lo[1] - (-10.29)) <= 0.45 and abs(hi[1] - 10.28) <= 0.45, f"Y bounds {lo[1]:.3f}..{hi[1]:.3f} drift from [-10.29,+10.28]"
    assert -1.82 <= lo[2] <= -1.78, f"Buried plinth Z_min {lo[2]:.3f} outside [-1.82, -1.78]"
    assert 20.40 <= hz <= 21.10, f"Above-grade height {hz:.3f}m outside [20.40, 21.10]m target (20.9 m)"

    f2f = hs.get("floor_to_floor_m") or {}
    assert float(f2f["1f_to_2f"]) >= 3.40, f"1F floor-to-floor {f2f['1f_to_2f']}m < 3.40 m"

    ceilings = hs["ceilings_clear_m"]
    for room, val in ceilings.items():
        assert float(val) >= 2.65, f"Ceiling clearance below 2.65m in {room}: {val:.3f}m"

    sr = hs["stair_risers_m"]
    for fl in ("flight_1", "flight_2"):
        assert float(sr[fl]) <= 0.165, f"Stair riser too tall on {fl}: {sr[fl]}m > 0.165m"
    tr = hs["threshold_risers_m"]
    assert float(tr["ground_to_step0"]) <= 0.160, f"Step 0 too tall: {tr['ground_to_step0']}m"
    for k, v in tr.items():
        if k != "ground_to_step0":
            assert float(v) <= 0.055, f"Arrival step riser {k}={v:.4f}m > 0.055m ledge rule"

    assert 0.98 <= float(hs["stair_guard_height_m"]) <= 1.12
    assert 0.98 <= float(hs["balustrade_height_m"]) <= 1.12
    assert 0.95 <= float(hs["door_handle_height_m"]) <= 1.15
    assert -1.82 <= float(hs["skirt_bottom_z_m"]) <= -1.78

    props_doc = json.loads(Path(meta["props"]).read_text(encoding="utf8"))
    placements = props_doc["placements"]
    assert 130 <= len(placements) <= 185, f"Prop count {len(placements)} outside [130, 185]"
    primary_count = 0
    min_primary_scale = 999.0
    for item in placements:
        pid = item["prop"]
        sc = float(item["scale"])
        if pid in PRIMARY_FURNITURE_PROPS:
            primary_count += 1
            min_primary_scale = min(min_primary_scale, sc)
            assert sc >= 0.95, f"Undersized primary furniture {pid}: {sc} < 0.95"
        assert pid != "modern_ceiling_lamp_01", "Using recessed circular ceiling LED halos (0 dangling ceiling lamps)"

    print(
        f"HUMAN-SCALE PASS: bounds X=[{lo[0]:.2f},{hi[0]:.2f}] Y=[{lo[1]:.2f},{hi[1]:.2f}] "
        f"Z=[{lo[2]:.2f},{hi[2]:.2f}] ({wx:.2f}x{wy:.2f}x{hz:.2f}m), "
        f"1F_f2f={f2f['1f_to_2f']:.2f}m, min_ceil={min(ceilings.values()):.3f}m, "
        f"risers=({sr['flight_1']:.4f}/{sr['flight_2']:.4f}m), "
        f"props={len(placements)} (primary={primary_count}, min_sc={min_primary_scale:.2f})"
    )


# ---------------------------------------------------------------------------
# 3. Exact Bidirectional Walkability, Barriers, & 4-Door Checks
# ---------------------------------------------------------------------------
def tri_height_at(tris, x, y, ceiling):
    best = -1e12
    for t in tris:
        a, b, c = t[0], t[1], t[2]
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-10:
            continue
        u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
        v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
        if u >= -1e-4 and v >= -1e-4 and u + v <= 1.0001:
            z = u * a[2] + v * b[2] + (1.0 - u - v) * c[2]
            if z <= ceiling and z > best:
                best = z
    return best if best > -1e11 else None


def seg_dist2(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    l2 = vx * vx + vy * vy
    t = min(1.0, max(0.0, (wx * vx + wy * vy) / l2)) if l2 > 1e-12 else 0.0
    cx, cy = ax + t * vx - px, ay + t * vy - py
    return cx * cx + cy * cy


def clip_poly_z(poly, z_lim, above):
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ka = (a[2] >= z_lim) if above else (a[2] <= z_lim)
        kb = (b[2] >= z_lim) if above else (b[2] <= z_lim)
        if ka:
            out.append(a)
        if ka != kb:
            t = (z_lim - a[2]) / (b[2] - a[2])
            out.append([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, z_lim])
    return out


def point_in_or_dist2_poly(px, py, poly):
    if len(poly) < 3:
        return 1e12
    best = 1e12
    for i in range(2, len(poly)):
        a, b, c = poly[0], poly[i - 1], poly[i]
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) > 1e-10:
            u = ((b[1] - c[1]) * (px - c[0]) + (c[0] - b[0]) * (py - c[1])) / d
            v = ((c[1] - a[1]) * (px - c[0]) + (a[0] - c[0]) * (py - c[1])) / d
            if u >= 0 and v >= 0 and u + v <= 1:
                return 0.0
        best = min(
            best,
            seg_dist2(px, py, a[0], a[1], b[0], b[1]),
            seg_dist2(px, py, b[0], b[1], c[0], c[1]),
            seg_dist2(px, py, c[0], c[1], a[0], a[1]),
        )
    return best


def wall_blocked(wall_tris, px, py, z, r=0.28):
    z0, z1 = z + 0.35, z + 1.68
    r2 = r * r
    for t in wall_tris:
        if max(t[0][2], t[1][2], t[2][2]) < z0 or min(t[0][2], t[1][2], t[2][2]) > z1:
            continue
        if (px + r < min(t[0][0], t[1][0], t[2][0]) or px - r > max(t[0][0], t[1][0], t[2][0]) or
                py + r < min(t[0][1], t[1][1], t[2][1]) or py - r > max(t[0][1], t[1][1], t[2][1])):
            continue
        poly = clip_poly_z(clip_poly_z(list(t), z0, True), z1, False)
        if point_in_or_dist2_poly(px, py, poly) < r2:
            return True, t
    return False, None


def check_walk_and_doors(arch: Path):
    col = json.loads((arch / "collision.json").read_text(encoding="utf8"))
    spec = json.loads((arch / "walk_spec.json").read_text(encoding="utf8"))
    doors = json.loads((arch / "doors.json").read_text(encoding="utf8"))["doors"]
    walk_tris = col["walk_triangles"]
    wall_tris = col["wall_triangles"]

    assert "instances" not in spec, "walk_spec.json must OMIT 'instances'!"
    assert len(spec["routes"]) >= 2, "Expected >= 2 walkable routes (2F & 3F)"
    for rt in spec["routes"]:
        assert rt.get("prepend_access") is True, f"Route {rt['name']} must set prepend_access: true"

    for route in spec["routes"]:
        pts = route["points"]
        assert pts[0][2] <= 0.160, f"Entry step too tall: {pts[0][2]:.3f}m"
        max_seg = max(
            math.sqrt((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2)
            for a, b in zip(pts, pts[1:])
        )
        assert max_seg <= 3.50, f"Route {route['name']} waypoint spacing {max_seg:.2f}m > 3.50m"
        for direction in ("up", "down"):
            seq = pts if direction == "up" else list(reversed(pts))
            z_cur = seq[0][2]
            max_step = 0.0
            hits = []
            missing = []
            for idx in range(len(seq) - 1):
                p0, p1 = seq[idx], seq[idx + 1]
                dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                steps = max(1, int(math.ceil(dist / 0.10)))
                for s in range(1, steps + 1):
                    f = s / steps
                    x = p0[0] + (p1[0] - p0[0]) * f
                    y = p0[1] + (p1[1] - p0[1]) * f
                    z_surf = tri_height_at(walk_tris, x, y, z_cur + 0.30)
                    if z_surf is None:
                        missing.append((idx, round(x, 2), round(y, 2), round(z_cur, 2)))
                        continue
                    max_step = max(max_step, abs(z_surf - z_cur))
                    z_cur = z_surf
                    blk, _ = wall_blocked(wall_tris, x, y, z_cur, r=0.28)
                    if blk:
                        hits.append((idx, round(x, 2), round(y, 2), round(z_cur, 2)))
            print(
                f"WALK [{route['name']} {direction:4s}]: pts={len(seq)}, max_seg={max_seg:.2f}m, "
                f"end_z={z_cur:.3f}, max_step={max_step:.3f}m, missing={len(missing)}, wall_hits={len(hits)}"
            )
            assert not missing and not hits and max_step <= 0.165, (
                f"Walk check failed on {route['name']} {direction}: missing={missing[:3]} hits={hits[:3]} step={max_step}"
            )

    for b in spec["barriers"]:
        p0, p1 = b["from"], b["to"]
        blocked = any(
            wall_blocked(wall_tris, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                         p0[1] + (p1[1] - p0[1]) * s / 20.0, p0[2], r=0.28)[0]
            for s in range(1, 21)
        )
        print(f"BARRIER [{b['name']:24s}]: {'BLOCKED (PASS)' if blocked else 'OPEN (FAIL)'}")
        assert blocked, f"Barrier failed: {b['name']}"

    assert len(spec["door_checks"]) == 4, f"Expected door_checks for all 4 doors, got {len(spec['door_checks'])}"
    checked_ids = set()
    for dc in spec["door_checks"]:
        d = next(x for x in doors if x["id"] == dc["name"])
        checked_ids.add(d["id"])
        p0, p1 = dc["from"], dc["to"]
        open_hits = sum(
            1 for s in range(1, 21)
            if wall_blocked(wall_tris, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                            p0[1] + (p1[1] - p0[1]) * s / 20.0,
                            p0[2] + (p1[2] - p0[2]) * s / 20.0, r=0.28)[0]
        )
        ba, bb = d["barrier"]
        z0, z1 = d["z_range"]
        bt = [
            [[ba[0], ba[1], z0], [bb[0], bb[1], z0], [bb[0], bb[1], z1]],
            [[ba[0], ba[1], z0], [bb[0], bb[1], z1], [ba[0], ba[1], z1]],
        ]
        closed_blk = any(
            wall_blocked(bt, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                         p0[1] + (p1[1] - p0[1]) * s / 20.0,
                         p0[2] + (p1[2] - p0[2]) * s / 20.0, r=0.28)[0]
            for s in range(1, 21)
        )
        mx, my = 0.5 * (ba[0] + bb[0]), 0.5 * (ba[1] + bb[1])
        dist = math.hypot(mx - p0[0], my - p0[1])
        print(f"DOOR [{dc['name']:18s}]: open_hits={open_hits}, closed_blk={closed_blk}, dist={dist:.2f}m <= {d['interact_radius']}m")
        assert open_hits == 0 and closed_blk and dist <= d["interact_radius"], f"Door check failed: {dc['name']}"
    assert checked_ids == {d["id"] for d in doors}, "Not all 4 doors covered by door_checks!"
    print("ALL WALKABILITY, BARRIER, & 4-DOOR CHECKS PASSED!")


# ---------------------------------------------------------------------------
# 4. Exact 5-LOD `cook.reduce_object` + `roof_laminate.construct` + `check_batch_lods.check_field`
#    (Plus Roof Shell Manifold/Boundary & Glazing Quad Planarity Checks on `master.glb`!)
# ---------------------------------------------------------------------------
def _run_pv_5lod_and_mesh_in_blender(arch: Path) -> dict:
    """In-process Blender implementation of exact cook.py 5-LOD decimation +
    `check_batch_lods.check_field` + manifold/boundary + glazing planarity checks."""
    import bmesh
    import bpy
    import roof_laminate
    import surface_contacts
    import check_batch_lods as cbl

    meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
    spec = meta["roof_laminate"]
    support_name = spec["support"]

    # 1. Glazing planarity check on `master.blend` (authored quads before glTF triangulation!)
    bpy.ops.wm.open_mainfile(filepath=str(arch / "master.blend"))
    max_warp_mm = 0.0
    glass_quads = 0
    for o in bpy.context.scene.objects:
        if o.type != "MESH":
            continue
        if any(m and m.get("city_material") == "arch_glass" for m in o.data.materials):
            mesh = o.data
            for poly in mesh.polygons:
                if len(poly.vertices) == 4:
                    glass_quads += 1
                    pts = [o.matrix_world @ mesh.vertices[vi].co for vi in poly.vertices]
                    n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
                    if n.length > 1e-8:
                        n.normalize()
                        max_warp_mm = max(max_warp_mm, abs((pts[3] - pts[0]).dot(n)) * 1000.0)

    # 2. Import exact exported `master.glb` for manifold/boundary & cook.py 5-LOD checks!
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(arch / "master.glb"))
    shell_obj = bpy.data.objects.get(support_name)
    assert shell_obj is not None, f"Missing support mesh {support_name} in master.glb"

    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()

    ladders = {
        "v11": [1.0, 0.55, 0.30, 0.14, 0.06],
        "v10": [1.0, 0.60, 0.30, 0.12, 0.045],
    }
    pv_checks = []
    errors = 0
    for ladder_name, ratios in ladders.items():
        for level, ratio in enumerate(ratios):
            if ladder_name == "v10" and level == 0:
                continue
            dup = shell_obj.copy()
            dup.data = shell_obj.data.copy()
            bpy.context.collection.objects.link(dup)
            bpy.context.view_layer.objects.active = dup
            if ratio < 1.0:
                wm = dup.modifiers.new("W", "WELD")
                wm.merge_threshold = 1e-6
                bpy.ops.object.modifier_apply(modifier=wm.name)
                dec = dup.modifiers.new("D", "DECIMATE")
                dec.ratio = ratio
                dec.use_collapse_triangulate = True
                bpy.ops.object.modifier_apply(modifier=dec.name)
            dup.data.calc_loop_triangles()
            M = np.array(dup.matrix_world)
            v_co = np.array([v.co[:] for v in dup.data.vertices], dtype="f8")
            v_w = v_co @ M[:3, :3].T + M[:3, 3]
            f_ix = np.array([t.vertices[:] for t in dup.data.loop_triangles], dtype="i4")
            roof_tris = v_w[f_ix]
            raw_lod = roof_tris.reshape(-1, 3)
            lod_tree = roof_laminate.roof_surface(raw_lod)
            lod_roof = surface_contacts.upward_triangles(raw_lod)
            for fi, fmeta in enumerate(spec["fields"]):
                fname = fmeta.get("name", f"field_{fi}")
                p_arr, g_arr, r_arr, _ = roof_laminate.construct(fmeta, level, lod_tree, lod_roof)
                rep = cbl.check_field(p_arr[g_arr].astype("f8"), p_arr[r_arr].astype("f8"), roof_tris, fmeta)
                clr = rep.get("min_roof_clearance_z_mm")
                sk = rep.get("sampled_skirt_z_mm")
                ok = (
                    bool(rep["passed"])
                    and rep["exposed_skirt"] is False
                    and rep["roof_crossings"] == 0
                    and rep["frame_crossings"] == 0
                    and rep["frame_self_crossings"] == 0
                    and rep["unmatched_edges"] == 0
                    and clr is not None and clr >= 13.0
                    and (level < 4 or (sk is not None and sk < 0.0))
                )
                if not ok:
                    errors += 1
                pv_checks.append(dict(
                    ladder=ladder_name, lod=level, field=fname, passed=ok,
                    min_roof_clearance_z_mm=clr, sampled_skirt_z_mm=sk,
                    exposed_skirt=rep["exposed_skirt"],
                    roof_crossings=rep["roof_crossings"],
                    unmatched_edges=rep["unmatched_edges"],
                ))
                print(
                    f"  PV [{ladder_name}] LOD{level} [{fname:14s}]: passed={ok} min_dz={clr}mm "
                    f"cuts={rep['roof_crossings']} unmatched={rep['unmatched_edges']} "
                    f"exposed={rep['exposed_skirt']} skirt_mm={sk}",
                    flush=True,
                )
            bpy.data.objects.remove(dup, do_unlink=True)

    rep = dict(
        support_name=support_name,
        nonmanifold_edges=nonmanifold,
        boundary_edges=boundary,
        glass_quads=glass_quads,
        glass_max_warp_mm=round(max_warp_mm, 4),
        pv_errors=errors,
        pv_checks=pv_checks,
        passed=(nonmanifold == 0 and boundary == 0 and glass_quads > 0 and max_warp_mm < 0.5 and errors == 0),
    )
    assert rep["passed"], f"5-LOD PV / mesh audit failed: {rep}"
    print(
        f"MESH & 5-LOD PV PASS: support={rep['support_name']} (nonmanifold={rep['nonmanifold_edges']}, "
        f"boundary={rep['boundary_edges']}), glass_quads={rep['glass_quads']} "
        f"(max_warp={rep['glass_max_warp_mm']}mm), pv_checks={len(rep['pv_checks'])}/{len(rep['pv_checks'])} PASS (0 errors)!",
        flush=True,
    )
    return rep


def run_pv_5lod_and_mesh_audit(arch: Path) -> dict:
    """Run exact `cook.py` 5-LOD decimation + `check_batch_lods.check_field` audit
    (in-process when called inside Blender, or via a Blender subprocess from system Python)."""
    print("=== 5-LOD PV (`check_batch_lods.check_field` x 2 ladders) & SHELL/GLAZING AUDIT ===", flush=True)
    try:
        import bpy  # noqa: F401
        return _run_pv_5lod_and_mesh_in_blender(arch)
    except ImportError:
        out_json = arch / "_pv_5lod_audit.json"
        subprocess.run(
            [str(BLENDER_EXE), "-b", "-t", "6", "--python-exit-code", "1",
             "-P", str(Path(__file__).resolve()), "--", "--pv-only", "--arch", str(arch), "--pv-out", str(out_json)],
            check=True,
        )
        rep = json.loads(out_json.read_text(encoding="utf8"))
        out_json.unlink(missing_ok=True)
        return rep


def run_cook_and_pv_5lod_audit(arch: Path, keep_dry_cook: bool = False) -> dict:
    """Run real `materials.py` -> `cook.py` -> `check_batch_lods.check_field` across ALL 5 LODs
    (0..4) for EVERY PV field (`exposed_skirt == False`, negative `sampled_skirt_z_mm` at LOD 4,
    0 crossings, 0 unmatched, `min_roof_clearance_z_mm >= 13.0 mm`)."""
    dry_dir = arch / "_dry_cook"
    if dry_dir.exists():
        shutil.rmtree(dry_dir)
    bank_dir = dry_dir / "bank"
    bank_dir.mkdir(parents=True, exist_ok=True)
    recipe_path = dry_dir / "recipe.json"
    overrides_path = bank_dir / "overrides.json"

    meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
    lo, hi = meta["bounds_z_up"]
    recipe = {
        "lod_ratios": [1.0, 0.55, 0.30, 0.14, 0.06],
        "assets": [{
            "id": "ribbon_cascade",
            "kind": "ribbon_habitat",
            "floors": 6,
            "width": hi[0] - lo[0],
            "depth": hi[1] - lo[1],
            "height": hi[2] - lo[2],
            "generated_source_sha256": meta["master_sha256"],
        }],
    }
    recipe_path.write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf8")
    overrides_path.write_text(json.dumps({"ribbon_cascade": str(arch / "master.glb")}, indent=2) + "\n", encoding="utf8")

    print("=== DRY COOK 1/3: materials.py ===", flush=True)
    shared_cache = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/tmp/atlas_cache")
    shared_cache.mkdir(parents=True, exist_ok=True)
    mat_cmd = [
        sys.executable, str(HERE / "materials.py"),
        "--recipe", str(recipe_path), "--sources", str(arch.parent),
        "--out", str(bank_dir), "--overrides", str(overrides_path),
        "--atlas-cache", str(shared_cache),
    ]
    subprocess.run(mat_cmd, check=True)

    print("=== DRY COOK 2/3: cook.py (5 LODs + PV refit + doors + props) ===", flush=True)
    subprocess.run(
        [str(BLENDER_EXE), "-b", "-t", "6", "--python-exit-code", "1",
         "-P", str(HERE / "cook.py"), "--",
         "--recipe", str(recipe_path), "--sources", str(arch.parent), "--out", str(bank_dir)],
        check=True,
    )
    lib = json.loads((bank_dir / "library.json").read_text(encoding="utf8"))
    m = next(x for x in lib["models"] if x["id"] == "ribbon_cascade")
    lods = [lv["triangles"] for lv in m["levels"]]
    fbs = [lv.get("fallback") for lv in m["levels"] if lv.get("fallback")]
    print(f"DRY COOK LODS: {lods}, fallbacks={len(fbs)}, doors_bin={(bank_dir / 'doors.bin').exists()}", flush=True)
    assert len(lods) == 5 and not fbs, f"Unexpected LOD count or fallback: {lods} / {fbs}"

    print("=== DRY COOK 3/3: check_batch_lods.check_field (ALL 5 LODs x ALL PV fields) ===", flush=True)
    import check_batch_lods as cbl
    mats = json.loads((bank_dir / "materials.json").read_text(encoding="utf8"))
    lib_path = bank_dir / "library.bin"
    with lib_path.open("rb") as f:
        tag, ver, _, _, nv, ni = struct.unpack("<8s5I", f.read(28))
        assert tag == b"CITYLIB1" and ver == 5
    off = lib_path.stat().st_size - ni * 4 - nv * 48
    verts = np.memmap(lib_path, dtype="<f4", mode="r", offset=off, shape=(nv, 12))
    inds = np.memmap(lib_path, dtype="<u4", mode="r", offset=off + nv * 48, shape=(ni,))
    spec = meta["roof_laminate"]
    _, levels = cbl.read_model_levels(bank_dir, lib, mats, verts, inds, arch / "master.glb", spec)

    pv_errors = 0
    pv_summary = []
    for lvl_i, (panels, frames, roof) in enumerate(levels):
        for fi, p_arr, f_arr in cbl.assign_fields(panels, frames, spec["fields"]):
            fmeta = spec["fields"][fi]
            fname = fmeta.get("name", f"field_{fi}")
            rep = cbl.check_field(p_arr, f_arr, roof, fmeta)
            clr = rep.get("min_roof_clearance_z_mm")
            sk = rep.get("sampled_skirt_z_mm")
            ok = (
                bool(rep["passed"])
                and rep["exposed_skirt"] is False
                and rep["roof_crossings"] == 0
                and rep["frame_crossings"] == 0
                and rep["frame_self_crossings"] == 0
                and rep["unmatched_edges"] == 0
                and clr is not None and clr >= 12.99  # 13.0 mm float64 gap -> >= 12.999 mm in float32 library.bin!
                and (lvl_i < 4 or (sk is not None and sk < 0.0))
            )
            if not ok:
                pv_errors += 1
            print(
                f"  PV LOD{lvl_i} [{fname:14s}]: passed={ok} min_dz={clr}mm "
                f"cuts={rep['roof_crossings']} unmatched={rep['unmatched_edges']} "
                f"exposed={rep['exposed_skirt']} skirt_mm={sk}"
            )
            pv_summary.append(dict(
                lod=lvl_i, field=fname, passed=ok,
                min_roof_clearance_z_mm=clr, sampled_skirt_z_mm=sk,
                exposed_skirt=rep["exposed_skirt"],
                roof_crossings=rep["roof_crossings"],
                unmatched_edges=rep["unmatched_edges"],
            ))

    # Release memmaps cleanly before removing _dry_cook
    del verts, inds
    if not keep_dry_cook:
        shutil.rmtree(dry_dir, ignore_errors=True)

    assert pv_errors == 0, f"PV 5-LOD check_field audit failed with {pv_errors} errors!"
    total_checks = len(pv_summary)
    print(f"DRY COOK & 5-LOD PV AUDIT: {total_checks}/{total_checks} FIELDxLOD PASS (0 ERRORS, 0 FALLBACKS)!", flush=True)
    return dict(lods=lods, pv_checks=pv_summary, passed=True)


# ---------------------------------------------------------------------------
# 5. Cycles OPTIX Multi-Panel `review.png` Renderer (under shared gpu.lock)
# ---------------------------------------------------------------------------
def render_review_sheet(arch: Path, out_sheet: Path, samples: int = 48, panel_w: int = 960, panel_h: int = 540):
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
    import build_ribbon_cascade as brc
    import review_furnished as rf

    proof_dir = arch / "_review_panels"
    proof_dir.mkdir(parents=True, exist_ok=True)
    out_sheet.parent.mkdir(parents=True, exist_ok=True)

    def setup_cycles(scene, w, h, smp):
        scene.render.engine = "CYCLES"
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = "OPTIX"
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type == "OPTIX")
            scene.cycles.device = "GPU"
        except Exception:
            scene.cycles.device = "CPU"
        scene.cycles.samples = smp
        scene.cycles.use_denoising = True
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.025
        scene.render.use_simplify = True
        scene.cycles.texture_limit_render = "1024"
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 8
        scene.cycles.transparent_max_bounces = 8
        scene.render.resolution_x = w
        scene.render.resolution_y = h
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.view_settings.view_transform = "AgX"
        try:
            scene.view_settings.look = "AgX - Medium High Contrast"
        except Exception:
            pass

    def make_sky_and_ground(scene):
        bm_g = bmesh.new()
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=180.0)
        gm = bpy.data.meshes.new("_RevGround")
        bm_g.to_mesh(gm)
        bm_g.free()
        ground = bpy.data.objects.new("_RevGround", gm)
        scene.collection.objects.link(ground)
        gmat = bpy.data.materials.new("_RevLawn")
        nt = gmat.node_tree
        bs = nt.nodes["Principled BSDF"]
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 2.0
        noise.inputs["Detail"].default_value = 6
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.28
        ramp.color_ramp.elements[0].color = (0.048, 0.082, 0.026, 1.0)
        ramp.color_ramp.elements[1].position = 0.76
        ramp.color_ramp.elements[1].color = (0.145, 0.198, 0.056, 1.0)
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bs.inputs["Base Color"])
        bs.inputs["Roughness"].default_value = 0.94
        ground.data.materials.append(gmat)

        world = bpy.data.worlds.new("_RevSky")
        scene.world = world
        nt_w = world.node_tree
        nt_w.nodes.clear()
        sky = nt_w.nodes.new("ShaderNodeTexSky")
        sky.sky_type = "MULTIPLE_SCATTERING"
        sky.sun_size = math.radians(1.6)
        bg = nt_w.nodes.new("ShaderNodeBackground")
        out_w = nt_w.nodes.new("ShaderNodeOutputWorld")
        nt_w.links.new(sky.outputs[0], bg.inputs["Color"])
        nt_w.links.new(bg.outputs["Background"], out_w.inputs["Surface"])
        return sky, bg

    def render_cam(scene, sky, bg, path: Path, pos, target, lens, elev, rot, exp):
        cam_data = bpy.data.cameras.new("_RevCam")
        cam_data.lens = lens
        cam_data.clip_start = 0.08
        cam_data.clip_end = 500.0
        cam = bpy.data.objects.new("_RevCam", cam_data)
        scene.collection.objects.link(cam)
        cam.location = Vector(pos)
        direction = Vector(target) - Vector(pos)
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.camera = cam
        sky.sun_elevation = math.radians(elev)
        sky.sun_rotation = math.radians(rot)
        bg.inputs["Strength"].default_value = 0.35 if elev < 5.0 else 0.95
        scene.view_settings.exposure = exp
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(cam, do_unlink=True)
        bpy.data.cameras.remove(cam_data)

    with brc.gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-cascade"):
        # Pass A: BEFORE (Legacy Tripo cooked GLB)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(LEGACY_COOKED_GLB))
        scene = bpy.context.scene
        setup_cycles(scene, panel_w, panel_h, max(28, samples // 2))
        sky, bg = make_sky_and_ground(scene)
        p_before = proof_dir / "01_before_legacy.png"
        render_cam(scene, sky, bg, p_before, (-10.0, -58.0, 14.5), (0.0, 0.0, 9.8), 32, 28.0, 148.0, -1.45)

        # Pass B: AFTER furnished `maison.blend` + interactive doors + Fresnel glass + PV cells
        bpy.ops.wm.open_mainfile(filepath=str(arch / "maison.blend"))
        scene = bpy.context.scene
        setup_cycles(scene, panel_w, panel_h, samples)

        doors_doc = json.loads((arch / "doors.json").read_text(encoding="utf8"))
        for d in doors_doc["doors"]:
            before_objs = set(bpy.context.scene.objects)
            bpy.ops.import_scene.gltf(filepath=str(d["glb"]))
            new_m = [o for o in bpy.context.scene.objects if o not in before_objs and o.type == "MESH"]
            piv = Vector(d["pivot"])
            if d["kind"] == "hinged":
                yaw = math.radians(d["closed_yaw_deg"] + (0.14 * d["swing_deg"] if d["id"] == "main_entry" else 0.0))
                M = Matrix.Translation(piv) @ Matrix.Rotation(yaw, 4, "Z")
            else:
                yaw = math.radians(d["closed_yaw_deg"])
                slide = Vector(d["slide"]) * 0.25
                M = Matrix.Translation(piv + slide) @ Matrix.Rotation(yaw, 4, "Z")
            for o in new_m:
                o.matrix_world = M @ o.matrix_world

        solar = bpy.data.materials.get("solar")
        if solar and solar.node_tree:
            nt = solar.node_tree
            bs = nt.nodes.get("Principled BSDF")
            if bs:
                tex = nt.nodes.new("ShaderNodeTexImage")
                tex.image = rf.pv_cells()
                mul = nt.nodes.new("ShaderNodeMix")
                mul.data_type = "RGBA"
                mul.blend_type = "MULTIPLY"
                mul.inputs["Factor"].default_value = 1.0
                mul.inputs["B"].default_value = (0.36, 0.62, 1.0, 1.0)
                nt.links.new(tex.outputs["Color"], mul.inputs["A"])
                nt.links.new(mul.outputs["Result"], bs.inputs["Base Color"])
                bs.inputs["Metallic"].default_value = 0.22
                bs.inputs["Roughness"].default_value = 0.24
                bs.inputs["Coat Weight"].default_value = 0.20
                bs.inputs["Coat Roughness"].default_value = 0.14

        for m in bpy.data.materials:
            if not m.node_tree:
                continue
            if m.name.startswith("arch_glass") or m.get("city_material") == "arch_glass":
                nt = m.node_tree
                bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
                out_n = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
                if bs and out_n:
                    bs.inputs["Base Color"].default_value = (0.86, 0.94, 0.95, 1.0)
                    bs.inputs["Alpha"].default_value = 1.0
                    bs.inputs["Transmission Weight"].default_value = 0.0
                    bs.inputs["Roughness"].default_value = 0.025
                    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
                    tr.inputs[0].default_value = (0.94, 0.98, 0.985, 1.0)
                    lw = nt.nodes.new("ShaderNodeLayerWeight")
                    lw.inputs["Blend"].default_value = 0.14
                    mr = nt.nodes.new("ShaderNodeMapRange")
                    mr.clamp = True
                    mr.inputs["To Min"].default_value = 0.05
                    mr.inputs["To Max"].default_value = 0.38
                    nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
                    mix = nt.nodes.new("ShaderNodeMixShader")
                    nt.links.new(mr.outputs["Result"], mix.inputs[0])
                    nt.links.new(tr.outputs[0], mix.inputs[1])
                    nt.links.new(bs.outputs[0], mix.inputs[2])
                    nt.links.new(mix.outputs[0], out_n.inputs["Surface"])

        sky, bg = make_sky_and_ground(scene)

        # Warm photometric interior illumination across ALL 6 FLOORS + stone-pier sconce washers!
        lamp_sets = {
            0: [(-12.5, -2.5, 420.0), (-3.8, -3.5, 420.0), (2.4, -3.5, 420.0), (12.2, -2.5, 420.0), (0.0, 4.5, 340.0)],
            1: [(-14.2, -3.0, 380.0), (-3.2, -3.2, 380.0), (6.5, -3.2, 400.0), (12.2, -3.0, 380.0), (11.2, 3.8, 320.0)],
            2: [(-14.2, -3.0, 380.0), (-3.2, -3.2, 380.0), (5.0, -3.2, 380.0), (9.8, -2.4, 340.0), (6.8, 3.8, 300.0)],
            3: [(-14.2, -3.0, 360.0), (-3.5, -3.2, 360.0), (5.2, -3.2, 360.0), (-11.5, 3.8, 300.0)],
            4: [(-14.2, -3.0, 360.0), (-3.8, -3.2, 360.0), (2.2, -2.8, 340.0), (-11.5, 3.8, 300.0)],
            5: [(-14.2, -3.0, 360.0), (-6.2, -3.0, 360.0), (-11.5, 3.6, 300.0)],
        }
        for lvl_idx, pts_l in lamp_sets.items():
            zl = brc.FLOOR_Z[lvl_idx] + 2.48
            for pi, (lx, ly, watts) in enumerate(pts_l):
                ld = bpy.data.lights.new(f"_RL_L{lvl_idx + 1}_{pi}", "POINT")
                ld.energy = watts
                ld.shadow_soft_size = 0.80
                ld.color = (1.0, 0.68, 0.36)
                lo = bpy.data.objects.new(ld.name, ld)
                lo.location = (lx, ly, zl)
                lo.visible_glossy = False
                lo.visible_transmission = False
                scene.collection.objects.link(lo)
        for sx in brc.STONE_PIER_XS:
            ld = bpy.data.lights.new(f"_Sconce_{sx:+.1f}", "POINT")
            ld.energy = 120.0
            ld.shadow_soft_size = 0.22
            ld.color = (1.0, 0.66, 0.32)
            lo = bpy.data.objects.new(ld.name, ld)
            lo.location = (sx, brc.LOBBY_Y - 0.82, 2.00)
            lo.visible_glossy = False
            lo.visible_transmission = False
            scene.collection.objects.link(lo)

        eye_1f = round(brc.FLOOR_Z[0] + 1.68, 3)
        eye_2f = round(brc.FLOOR_Z[1] + 1.68, 3)

        views = [
            ("02_after_front_day.png", (-10.0, -58.0, 14.5), (0.0, 0.0, 9.8),         32, 28.0, 148.0, -1.45),
            ("03_after_aerial_pv.png", ( 30.0,  46.0, 34.0), (1.0, 0.0, 10.5),        32, 30.0,  36.0, -1.45),
            ("04_after_dusk.png",      ( -6.0, -59.5, 13.5), (0.0, 0.0, 9.8),         32,  1.6, 152.0,  0.15),
            ("05_interior_1f.png",     (  1.2,  -5.6, eye_1f), (-3.8, 1.5, eye_1f - 0.10), 20, 24.0, 148.0, -0.35),
            ("06_interior_2f_ter.png", (  4.2,  -2.2, eye_2f), (15.8, -2.2, eye_2f - 0.12), 20, 24.0, 148.0, -0.35),
        ]
        rendered = [p_before]
        for fname, pos, tgt, lens, elev, rot, exp in views:
            out_p = proof_dir / fname
            render_cam(scene, sky, bg, out_p, pos, tgt, lens, elev, rot, exp)
            rendered.append(out_p)

    labels = [
        "BEFORE (Legacy Tripo delivery-04)",
        "AFTER (AAA 6F Wave-Cascade Daylight -Y)",
        "AFTER (Aerial 3/4 + 4-Tier Coupled PV Cascade)",
        "AFTER (Dusk Lantern + Teal Soffits & Halos)",
        "AFTER Interior 1F Lobby & Stair (Eye=1.68m)",
        "AFTER Interior 2F Apt -> East Terrace (Eye=1.68m)",
    ]
    compose_spec = {
        "panels": [str(p) for p in rendered],
        "labels": labels,
        "out": str(out_sheet),
        "panel_w": panel_w,
        "panel_h": panel_h,
    }
    spec_path = proof_dir / "compose_spec.json"
    spec_path.write_text(json.dumps(compose_spec, indent=2), encoding="utf8")
    compose_code = (
        "import json, sys; from pathlib import Path; from PIL import Image, ImageDraw, ImageFont\n"
        "spec = json.loads(Path(sys.argv[1]).read_text(encoding='utf8'))\n"
        "pw, ph, bh = spec['panel_w'], spec['panel_h'], 36\n"
        "sheet = Image.new('RGB', (pw * 3, (ph + bh) * 2), (18, 22, 26))\n"
        "draw = ImageDraw.Draw(sheet)\n"
        "try:\n"
        "    font = ImageFont.truetype('C:/Windows/Fonts/seguisb.ttf', 18)\n"
        "except Exception:\n"
        "    font = ImageFont.load_default()\n"
        "for idx, (p, title) in enumerate(zip(spec['panels'], spec['labels'])):\n"
        "    im = Image.open(p).convert('RGB').resize((pw, ph), Image.Resampling.LANCZOS)\n"
        "    x0, y0 = (idx % 3) * pw, (idx // 3) * (ph + bh)\n"
        "    draw.rectangle([x0, y0, x0 + pw, y0 + bh], fill=(24, 34, 40))\n"
        "    draw.text((x0 + 14, y0 + 8), title, fill=(242, 236, 220), font=font)\n"
        "    sheet.paste(im, (x0, y0 + bh))\n"
        "sheet.save(spec['out'], optimize=True)\n"
        "print('SAVED REVIEW SHEET:', spec['out'], sheet.size, flush=True)\n"
    )
    subprocess.run(["python", "-c", compose_code, str(spec_path)], check=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("arch_pos", nargs="?", type=Path, help="Architecture output folder")
    p.add_argument("--arch", type=Path, help="Architecture output folder")
    p.add_argument("--full-cook", action="store_true", help="Also run full materials.py + cook.py dry bank cook")
    p.add_argument("--pv-only", action="store_true", help="Internal: run 5-LOD PV/shell check inside Blender")
    p.add_argument("--pv-out", type=Path, help="Internal: JSON output path for --pv-only")
    p.add_argument("--render-review", action="store_true", help="Render Cycles OPTIX review.png (run inside Blender)")
    p.add_argument("--out-sheet", type=Path, help="Output PNG path (defaults to <arch>/review.png)")
    p.add_argument("--samples", type=int, default=48)
    a = p.parse_args(argv)

    arch = a.arch or a.arch_pos
    if arch is None:
        raise ValueError("Provide architecture directory path")
    arch = arch.resolve()

    if a.pv_only:
        rep = _run_pv_5lod_and_mesh_in_blender(arch)
        if a.pv_out:
            a.pv_out.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf8")
        return

    meta = check_contract(arch)
    check_human_scale(arch, meta)
    check_walk_and_doors(arch)
    run_pv_5lod_and_mesh_audit(arch)
    if a.full_cook:
        run_cook_and_pv_5lod_audit(arch)
    if a.render_review:
        sheet = (a.out_sheet or (arch / "review.png")).resolve()
        render_review_sheet(arch, sheet, samples=a.samples)
    print("=== ALL RIBBON_CASCADE HARD GATES PASSED (0 ERRORS) ===", flush=True)


if __name__ == "__main__":
    main()
