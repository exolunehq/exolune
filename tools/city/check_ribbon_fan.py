"""Comprehensive local pre-handoff contract, sole-ceramic, 1:1 human-scale, 4-door
walkability verifier, real 5-LOD `check_batch_lods.check_field` PV audit (all 3 domes
across LODs 0..4 with `exposed_skirt == False` and negative `sampled_skirt_z_mm` at LOD 4),
and Cycles OPTIX BEFORE/AFTER exterior + aerial PV + dusk + interior `review.png` renderer
for `ribbon_fan` (Lot C2b).

Usage:
  1. Full Python audit (contract + sole ceramic + 1:1 scale + walk + 4 doors + 5-LOD PV cook):
       python tools/city/check_ribbon_fan.py G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_fan --cook-dry-run

  2. Blender Cycles OPTIX 6-panel review contact sheet (`review.png`, acquires shared gpu.lock):
       blender -b -t 4 --python-exit-code 1 -P tools/city/check_ribbon_fan.py -- ^
           --proof --arch G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_fan ^
           --out-sheet G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_fan/review.png --samples 48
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

EXPECTED_TRIPO_SHA = "ed4119845ee9ac1610f3c610278f357e18f68a11d7e8bc693dc6ad068ed0bf25"
LEGACY_COOKED_GLB = Path(r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/ribbon_fan/master.glb")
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
# 1. Contract, Provenance, SOLE `ceramic` User, Lightmap, & Tool Hash Audit
# ---------------------------------------------------------------------------
def check_contract(arch: Path) -> dict:
    meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
    assert meta["id"] == "ribbon_fan", f"Wrong id: {meta['id']}"
    assert meta["kind"] == "ribbon_habitat" and meta["floors"] == 6
    assert meta["tripo_source_sha256"] == EXPECTED_TRIPO_SHA, "Tripo draft SHA mismatch!"
    assert meta["triangles"] <= 56000, f"LOD0 exceeds <=56,000 budget: {meta['triangles']}"
    assert meta["art_accepted"] is False and meta["performance_accepted"] is False

    # Verify -Y primary entry + fittings contract
    fit = meta["fittings"]
    assert fit["approach_clear"] is True
    assert len(fit["primary_entries"]) >= 1
    pe = fit["primary_entries"][0]
    assert abs(pe[0]) < 0.05 and pe[1] < -5.0, f"Primary entry must be on -Y front facade: {pe}"
    for req in ("door", "threshold", "handle"):
        assert fit["parts"].get(req, 0) >= 1, f"Missing fitting {req}"
    assert "primary_entry" in (fit.get("assemblies") or {}), "Missing assemblies.primary_entry"

    # Verify walk_spec.json omits "instances" and sets "prepend_access": true
    ws = json.loads((arch / "walk_spec.json").read_text(encoding="utf8"))
    assert "instances" not in ws, "walk_spec.json MUST OMIT 'instances'!"
    assert ws.get("prepend_access") is True, "walk_spec.json must have prepend_access: true"
    for rt in ws.get("routes", []):
        assert rt.get("prepend_access") is True, f"Route {rt['name']} must have prepend_access: true"

    assert sha256(arch / "master.glb") == meta["master_sha256"], "master.glb hash mismatch"
    for role in ("tripo_source", "props", "collision", "doors", "lightmap"):
        assert meta.get(role), f"Missing {role} in source.json"
        assert sha256(Path(meta[role])) == meta[role + "_sha256"], f"Hash mismatch: {role}"

    # Verify SOLE `ceramic` material user in master.glb = roof_laminate.support
    raw_glb = (arch / "master.glb").read_bytes()
    jlen = struct.unpack_from("<I", raw_glb, 12)[0]
    glb = json.loads(raw_glb[20:20 + jlen])
    mat_profiles = meta.get("material_profiles") or {}
    ceramic_nodes = []
    for node in glb.get("nodes", []):
        if "mesh" not in node:
            continue
        for prim in glb["meshes"][node["mesh"]].get("primitives", []):
            mname = glb["materials"][prim["material"]]["name"]
            prof = mat_profiles.get(mname) or {}
            if mname == "ceramic" or prof.get("city_material") == "ceramic":
                ceramic_nodes.append(node["name"])
    support_name = meta["roof_laminate"]["support"]
    assert ceramic_nodes == [support_name], (
        f"SOLE ceramic material user must be [{support_name}], got {ceramic_nodes}"
    )

    # Verify all 4 interactive CITYDOR1 door GLBs
    doors_doc = json.loads(Path(meta["doors"]).read_text(encoding="utf8"))
    doors = doors_doc.get("doors") or []
    assert len(doors) == 4, f"Expected 4 interactive CITYDOR1 doors, got {len(doors)}"
    for d in doors:
        assert sha256(Path(d["glb"])) == d["glb_sha256"], f"Door GLB SHA mismatch: {d['id']}"
    dc_names = {dc["name"] for dc in ws.get("door_checks", [])}
    door_ids = {d["id"] for d in doors}
    assert dc_names == door_ids, f"door_checks mismatch: {dc_names} vs {door_ids}"

    # Verify furnished_contacts & lightmap_furnished.png
    assert (arch / "lightmap.png").is_file(), "Missing lightmap.png"
    assert (arch / "lightmap_furnished.png").is_file(), "Missing lightmap_furnished.png"
    fc = meta.get("furnished_contacts")
    assert fc, "Missing furnished_contacts (run furnished_contacts.py!)"
    assert sha256(arch / "maison.blend") == fc["blend_sha256"], "maison.blend hash mismatch"
    assert fc["lightmap_seams"]["conflicting_texels"] == 0, "Non-zero UV1 conflicts!"
    assert Path(meta["lightmap"]).name == "lightmap_furnished.png", "source.json lightmap must point to lightmap_furnished.png"

    for fname, digest in meta["tools"].items():
        assert sha256(HERE / fname) == digest, f"Stale tool hash for {fname}"

    rl = meta.get("roof_laminate") or {}
    fields = rl.get("fields") or []
    assert len(fields) == 3, f"Expected 3 solar PV dome fields, got {len(fields)}"
    preflight = rl.get("preflight_lods") or []
    assert len(preflight) >= 15, f"Expected >= 15 PV preflight records (3x5), got {len(preflight)}"
    min_pv_clr = min(float(rec["clearance_m"]) for rec in preflight)
    assert min_pv_clr >= 0.013, f"PV 5-LOD clearance below 13mm: {min_pv_clr*1000:.2f}mm"

    lm = read_png_rgba(Path(meta["lightmap"]))
    ao_mean = float(lm[:, :, 0].mean() / 255.0)
    sky_mean = float(lm[:, :, 1].mean() / 255.0)
    lamp_p95 = float(np.percentile(lm[:, :, 2], 95) / 255.0)
    assert lamp_p95 >= 0.20, f"Weak warm dusk LampGI p95={lamp_p95:.3f}"

    print(
        f"CONTRACT PASS: id={meta['id']}, tris={meta['triangles']}, sole_ceramic={ceramic_nodes[0]}, "
        f"doors={len(doors)}, pv_fields={len(fields)} (min_5lod_clr={min_pv_clr*1000:.1f}mm), "
        f"props={fc['placements']}, uv1_conflicts=0, contacts={fc['covered_texels']}, "
        f"LM(AO={ao_mean:.2f},Sky={sky_mean:.2f},Lamp95={lamp_p95:.2f}), "
        f"all {len(meta['tools'])} tool hashes verified!"
    )
    return meta


# ---------------------------------------------------------------------------
# 2. 1:1 Human-Scale, Bounds, & Props Audit
# ---------------------------------------------------------------------------
def check_human_scale(arch: Path, meta: dict):
    hs = meta.get("human_scale")
    assert hs, "Missing human_scale block in source.json"

    lo, hi = meta["bounds_z_up"]
    wx, wy, hz = hi[0] - lo[0], hi[1] - lo[1], hi[2]
    assert abs(lo[0] + 20.32) <= 0.45 and abs(hi[0] - 20.32) <= 0.45, f"X bounds drift: [{lo[0]:.3f}, {hi[0]:.3f}]"
    assert abs(lo[1] + 11.56) <= 0.45 and abs(hi[1] - 11.55) <= 0.45, f"Y bounds drift: [{lo[1]:.3f}, {hi[1]:.3f}]"
    assert -1.82 <= lo[2] <= -1.78, f"Buried plinth bottom Z={lo[2]:.3f}m must be -1.80m"
    assert 20.60 <= hz <= 21.10, f"Above-grade height {hz:.3f}m outside [20.6, 21.1]m target"

    ceilings = hs["ceilings_clear_m"]
    assert float(ceilings["l1_lobby"]) >= 3.40, f"1F lobby ceiling below 3.40m: {ceilings['l1_lobby']:.3f}m"
    for room, val in ceilings.items():
        assert float(val) >= 2.65, f"Ceiling clearance below 2.65m in {room}: {val:.3f}m"

    sr = hs["stair_risers_m"]
    for fl in ("flight_1", "flight_2"):
        assert float(sr[fl]) <= 0.165, f"Stair riser > 0.165m on {fl}: {sr[fl]}m"
    tr = hs["threshold_risers_m"]
    assert float(tr["ground_to_step0"]) <= 0.160, f"Step 0 too tall: {tr['ground_to_step0']}m"
    for k, v in tr.items():
        if k != "ground_to_step0":
            assert float(v) <= 0.055, f"Arrival step riser {k}={v:.4f}m > 0.055m ledge rule"

    assert 0.98 <= float(hs["stair_guard_height_m"]) <= 1.12
    assert 0.98 <= float(hs["balustrade_height_m"]) <= 1.12
    assert 0.95 <= float(hs["door_handle_height_m"]) <= 1.15

    props_doc = json.loads(Path(meta["props"]).read_text(encoding="utf8"))
    placements = props_doc["placements"]
    assert 130 <= len(placements) <= 185, f"Prop count {len(placements)} outside [130, 185]"
    primary_count = 0
    min_primary_scale = 999.0
    ceiling_lamps = []
    for item in placements:
        pid = item["prop"]
        sc = float(item["scale"])
        if pid in PRIMARY_FURNITURE_PROPS:
            primary_count += 1
            min_primary_scale = min(min_primary_scale, sc)
            assert sc >= 0.95, f"Undersized primary furniture {pid}: {sc} < 0.95"
        if pid == "modern_ceiling_lamp_01":
            ceiling_lamps.append(item)
    assert len(ceiling_lamps) == 0, "Using recessed circular LED ceiling halos instead of low hanging lamps"

    print(
        f"HUMAN-SCALE PASS: bounds=[{lo[0]:.2f}..{hi[0]:.2f}]x[{lo[1]:.2f}..{hi[1]:.2f}]x[{lo[2]:.2f}..{hi[2]:.2f}]m, "
        f"1F_ceil={ceilings['l1_lobby']:.3f}m, min_ceil={min(ceilings.values()):.3f}m, "
        f"risers=({sr['flight_1']:.4f}/{sr['flight_2']:.4f}m), "
        f"props={len(placements)} (primary={primary_count}, min_sc={min_primary_scale:.2f})"
    )


# ---------------------------------------------------------------------------
# 3. Exact Bidirectional Walkability, Barriers, & 4 Interactive Door Checks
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

    for route in spec["routes"]:
        pts = route["points"]
        assert pts[0][2] <= 0.160, f"Entry step too tall: {pts[0][2]:.3f}m"
        for direction in ("up", "down"):
            seq = pts if direction == "up" else list(reversed(pts))
            z_cur = seq[0][2]
            max_step = 0.0
            hits, missing = [], []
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
            print(f"WALK [{route['name']:34s} {direction:4s}]: pts={len(seq)}, end_z={z_cur:.3f}, "
                  f"max_step={max_step:.3f}m, missing={len(missing)}, wall_hits={len(hits)}")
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

    for dc in spec["door_checks"]:
        d = next(x for x in doors if x["id"] == dc["name"])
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

    print("ALL WALKABILITY, BARRIER, & 4-DOOR CHECKS PASSED!")


# ---------------------------------------------------------------------------
# 4. Real 5-LOD materials.py + cook.py + check_batch_lods.check_field Audit
# ---------------------------------------------------------------------------
def run_cook_dry_run(arch: Path):
    """Run real `materials.py` -> `cook.py` -> `check_batch_lods.check_field` across ALL 5 LODs (0..4)
    using the exact city cook ladder [1.0, 0.6, 0.3, 0.12, 0.045] for all 3 PV domes!"""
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
        "lod_ratios": [1.0, 0.6, 0.3, 0.12, 0.045],
        "assets": [{
            "id": "ribbon_fan",
            "kind": "ribbon_habitat",
            "floors": 6,
            "width": hi[0] - lo[0],
            "depth": hi[1] - lo[1],
            "height": hi[2] - lo[2],
            "generated_source_sha256": meta["master_sha256"],
        }],
    }
    recipe_path.write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf8")
    overrides_path.write_text(json.dumps({"ribbon_fan": str(arch / "master.glb")}, indent=2) + "\n", encoding="utf8")

    print("=== DRY COOK 1/3: materials.py ===", flush=True)
    mat_cmd = [
        sys.executable, str(HERE / "materials.py"),
        "--recipe", str(recipe_path), "--sources", str(arch.parent),
        "--out", str(bank_dir), "--overrides", str(overrides_path),
    ]
    atlas_cache = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/cache")
    if atlas_cache.is_dir():
        mat_cmd.extend(["--atlas-cache", str(atlas_cache)])
    subprocess.run(mat_cmd, check=True)

    print("=== DRY COOK 2/3: cook.py (5 LODs [1.0, 0.6, 0.3, 0.12, 0.045] + PV refit + doors + props) ===", flush=True)
    subprocess.run(
        [str(BLENDER_EXE), "-b", "-t", "4", "--python-exit-code", "1",
         "-P", str(HERE / "cook.py"), "--",
         "--recipe", str(recipe_path), "--sources", str(arch.parent), "--out", str(bank_dir)],
        check=True,
    )
    lib = json.loads((bank_dir / "library.json").read_text(encoding="utf8"))
    m = next(x for x in lib["models"] if x["id"] == "ribbon_fan")
    lods = [lv["triangles"] for lv in m["levels"]]
    fbs = [lv.get("fallback") for lv in m["levels"] if lv.get("fallback")]
    print(f"DRY COOK LODS: {lods}, fallbacks={len(fbs)}, doors_bin={(bank_dir / 'doors.bin').exists()}", flush=True)
    assert len(lods) == 5 and not fbs, f"Unexpected LOD count or fallback: {lods} / {fbs}"

    print("=== DRY COOK 3/3: check_batch_lods.check_field (3 PV fields x 5 LODs) ===", flush=True)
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
            skirt_mm = rep.get("sampled_skirt_z_mm")
            clr_mm = rep.get("min_roof_clearance_z_mm")
            ok = (
                bool(rep["passed"])
                and rep.get("exposed_skirt") is False
                and skirt_mm is not None and skirt_mm < 0.0
                and rep.get("roof_crossings", 1) == 0
                and rep.get("frame_crossings", 1) == 0
                and rep.get("frame_self_crossings", 1) == 0
                and rep.get("unmatched_edges", 1) == 0
                and clr_mm is not None and clr_mm >= 12.995
            )
            if not ok:
                pv_errors += 1
            pv_summary.append(dict(lod=lvl_i, field=fname, **rep))
            print(
                f"  PV LOD{lvl_i} {fname:9s}: passed={rep['passed']} exposed={rep.get('exposed_skirt')} "
                f"skirt_mm={skirt_mm} min_dz={clr_mm}mm cuts={rep.get('roof_crossings')} "
                f"fcuts={rep.get('frame_crossings')} unm={rep.get('unmatched_edges')}"
            )
    verts._mmap.close()
    inds._mmap.close()
    del verts, inds
    shutil.rmtree(dry_dir, ignore_errors=True)
    assert pv_errors == 0, f"PV 5-LOD audit failed with {pv_errors} errors!"
    print("DRY COOK & 5-LOD PV AUDIT: 15/15 FIELDxLOD PASS (0 ERRORS, 0 FALLBACKS)!", flush=True)


# ---------------------------------------------------------------------------
# 5. Cycles OPTIX BEFORE/AFTER + Aerial PV + Dusk + Interior `review.png`
# ---------------------------------------------------------------------------
def render_proof_sheet(arch: Path, out_sheet: Path, samples: int = 48, panel_w: int = 960, panel_h: int = 540):
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
    import build_ribbon_fan as brf
    import review_furnished as rf

    proof_dir = arch / "_proof"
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
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 8
        scene.cycles.transparent_max_bounces = 8
        scene.render.use_simplify = True
        scene.cycles.texture_limit_render = "512"
        scene.render.use_persistent_data = False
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
        gm = bpy.data.meshes.new("_ProofGround")
        bm_g.to_mesh(gm)
        bm_g.free()
        ground = bpy.data.objects.new("_ProofGround", gm)
        scene.collection.objects.link(ground)
        gmat = bpy.data.materials.new("_ProofLawn")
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

        world = bpy.data.worlds.new("_ProofSky")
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
        cam_data = bpy.data.cameras.new("_ProofCam")
        cam_data.lens = lens
        cam_data.clip_start = 0.08
        cam_data.clip_end = 450.0
        cam = bpy.data.objects.new("_ProofCam", cam_data)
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

    with brf.gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-fan"):
        # --- Pass A: Render BEFORE (Legacy Tripo delivery-04 GLB) ---
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(LEGACY_COOKED_GLB))
        scene = bpy.context.scene
        setup_cycles(scene, panel_w, panel_h, max(28, samples // 2))
        sky, bg = make_sky_and_ground(scene)
        p_before = proof_dir / "01_before_legacy.png"
        render_cam(scene, sky, bg, p_before, (-4.0, -58.0, 15.2), (0.0, 0.0, 10.6), 34, 28, 148, -1.45)

        # --- Pass B: Open AFTER furnished `maison.blend` + import interactive doors + Fresnel glass & PV ---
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
                slide = Vector(d["slide"]) * 0.30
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
                nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
                bs.inputs["Metallic"].default_value = 0.35
                bs.inputs["Roughness"].default_value = 0.20
                bs.inputs["Coat Weight"].default_value = 0.28
                bs.inputs["Coat Roughness"].default_value = 0.12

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
                    mr.inputs["To Max"].default_value = 0.36
                    nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
                    mix = nt.nodes.new("ShaderNodeMixShader")
                    nt.links.new(mr.outputs["Result"], mix.inputs[0])
                    nt.links.new(tr.outputs[0], mix.inputs[1])
                    nt.links.new(bs.outputs[0], mix.inputs[2])
                    nt.links.new(mix.outputs[0], out_n.inputs["Surface"])

        sky, bg = make_sky_and_ground(scene)

        # Warm photometric interior lighting across ALL 6 FLOORS + stone-pier sconce washers!
        for lvl_idx, zf in enumerate(brf.FLOOR_Z):
            zl = zf + (2.95 if lvl_idx == 0 else 2.38)
            wx = 10.2 + 0.35 * max(0, lvl_idx - 1)
            pts_l = (
                [(0.0, -4.6, 380.0), (-6.4, -3.4, 340.0), (6.4, -3.4, 340.0), (0.0, 5.0, 280.0)]
                if lvl_idx == 0 else
                [(0.0, -5.2, 320.0), (0.0, 5.2, 240.0), (-wx, -3.8, 340.0), (wx, -3.8, 340.0),
                 (-wx, 3.8, 260.0), (wx, 3.8, 260.0)]
            )
            for pi, (lx, ly, watts) in enumerate(pts_l):
                ld = bpy.data.lights.new(f"_RL_L{lvl_idx+1}_{pi}", "POINT")
                ld.energy = watts
                ld.shadow_soft_size = 0.75
                ld.color = (1.0, 0.68, 0.36)
                lo = bpy.data.objects.new(ld.name, ld)
                lo.location = (lx, ly, zl)
                lo.visible_glossy = False
                lo.visible_transmission = False
                scene.collection.objects.link(lo)
        for sx in (-9.15, 9.15):
            ld = bpy.data.lights.new(f"_Sconce_{sx:+.1f}", "POINT")
            ld.energy = 125.0
            ld.shadow_soft_size = 0.22
            ld.color = (1.0, 0.66, 0.32)
            lo = bpy.data.objects.new(ld.name, ld)
            lo.location = (sx, -8.35, 2.02)
            lo.visible_glossy = False
            lo.visible_transmission = False
            scene.collection.objects.link(lo)

        eye_1f = round(brf.FLOOR_Z[0] + 1.68, 3)
        eye_2f = round(brf.FLOOR_Z[1] + 1.68, 3)

        views = [
            ("02_after_day.png",     (-4.0, -58.0, 15.2), (0.0, 0.0, 10.6),          34, 28.0, 148.0, -1.45),
            ("03_after_aerial.png",  (24.0,  48.0, 32.0), (0.0, 0.0, 11.5),          34, 28.0,  34.0, -1.45),
            ("04_after_dusk.png",    ( 0.0, -59.5, 13.8), (0.0, 0.0, 10.5),          34,  1.5, 152.0,  0.15),
            ("05_interior_1f.png",   ( 2.8,  -6.2, eye_1f), (-6.8, -1.5, eye_1f - 0.12), 20, 24.0, 148.0, -0.35),
            ("06_interior_2f.png",   ( 5.0,  -2.4, eye_2f), (10.4, -4.4, eye_2f - 0.15), 22, 24.0, 148.0, -0.30),
        ]
        rendered = [p_before]
        for fname, pos, tgt, lens, elev, rot, exp in views:
            out_p = proof_dir / fname
            render_cam(scene, sky, bg, out_p, pos, tgt, lens, elev, rot, exp)
            rendered.append(out_p)

    labels = [
        "BEFORE (Legacy Tripo delivery-04)",
        "AFTER (AAA 6F Butterfly Daylight)",
        "AFTER (Rear 360 + 3 Solar PV Domes)",
        "AFTER (Dusk Cove LEDs + 6F Halos)",
        "AFTER Interior 1F Lobby (Eye=1.68m)",
        "AFTER Interior 2F Wing (Eye=1.68m)",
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
    p.add_argument("--cook-dry-run", action="store_true", help="Run real 5-LOD materials.py + cook.py + check_batch_lods")
    p.add_argument("--proof", action="store_true", help="Render Cycles OPTIX 6-panel review.png (in Blender)")
    p.add_argument("--out-sheet", type=Path, help="Output PNG path for review sheet")
    p.add_argument("--samples", type=int, default=48)
    a = p.parse_args(argv)

    arch = a.arch or a.arch_pos
    if arch is None:
        raise ValueError("Provide architecture directory path")
    arch = arch.resolve()

    if a.proof:
        sheet = (a.out_sheet or (arch / "review.png")).resolve()
        render_proof_sheet(arch, sheet, samples=a.samples)
        return

    meta = check_contract(arch)
    check_human_scale(arch, meta)
    check_walk_and_doors(arch)
    if a.cook_dry_run:
        run_cook_dry_run(arch)


if __name__ == "__main__":
    main()
