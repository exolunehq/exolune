"""Pre-handoff contract, 1:1 human-scale, SOLE-ceramic, glazing-planarity, 4-door +
2F-skybridge walkability verifier, real 5-LOD `materials.py` + `cook.py` +
`check_batch_lods.check_field` PV auditor, and Cycles OPTIX `review.png` contact-sheet
renderer for `ribbon_twin_loft` (Lot C2b).

Usage:
  1. Full Python + 5-LOD dry-cook audit:
       python tools/city/check_ribbon_twin_loft.py G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_twin_loft --cook-dry-run

  2. Blender Cycles OPTIX BEFORE/AFTER + Dusk + Skybridge Interior `review.png` (acquires shared gpu.lock!):
       blender -b -t 6 --python-exit-code 1 -P tools/city/check_ribbon_twin_loft.py -- ^
           --proof --arch G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_twin_loft ^
           --out-sheet G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_twin_loft/review.png --samples 48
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

EXPECTED_TRIPO_SHA = "729416e97c6e86e082eae1081819d31821ec35284f525286677679957dbe873d"
LEGACY_COOKED_GLB = Path(r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/ribbon_twin_loft/master.glb")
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
    """Dependency-free 8-bit RGBA PNG decoder for lightmap sanity checks."""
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
# 1. Contract, Provenance, SOLE-Ceramic, Lightmap & Tool Hash Audit
# ---------------------------------------------------------------------------
def check_contract(arch: Path) -> dict:
    meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
    assert meta["id"] == "ribbon_twin_loft", f"Wrong id: {meta['id']}"
    assert meta["kind"] == "ribbon_habitat" and meta["floors"] == 6
    assert meta["tripo_source_sha256"] == EXPECTED_TRIPO_SHA, "Tripo draft SHA mismatch!"
    assert meta["triangles"] <= 56000, f"LOD0 exceeds <=56,000 budget: {meta['triangles']}"
    assert meta["art_accepted"] is False and meta["performance_accepted"] is False

    # Verify SOLE `ceramic` material user in master.glb + material_profiles
    ceramic_mats = [
        mname for mname, prof in (meta.get("material_profiles") or {}).items()
        if prof.get("city_material") == "ceramic"
    ]
    assert ceramic_mats == ["ceramic"], f"Expected sole ceramic material ['ceramic'], got {ceramic_mats}"
    raw_glb = (arch / "master.glb").read_bytes()
    glb_doc = json.loads(raw_glb[20:20 + struct.unpack_from("<I", raw_glb, 12)[0]])
    cer_nodes = []
    for n in glb_doc.get("nodes", []):
        if "mesh" not in n:
            continue
        for pr in glb_doc["meshes"][n["mesh"]].get("primitives", []):
            mname = glb_doc["materials"][pr["material"]]["name"]
            if mname in ceramic_mats or mname.split(".")[0] in ceramic_mats:
                cer_nodes.append(n["name"])
    assert cer_nodes == ["ribbon_roof_domes"], f"SOLE ceramic user violated in master.glb: {cer_nodes}"

    fit = meta["fittings"]
    assert fit["approach_clear"] is True
    assert len(fit["primary_entries"]) >= 1
    assert fit["primary_entries"][0][1] < -8.0, f"Primary entry must be on -Y front facade: {fit['primary_entries'][0]}"
    for req in ("door", "threshold", "handle"):
        assert fit["parts"].get(req, 0) >= 1, f"Missing fitting {req}"
    assert "primary_entry" in (fit.get("assemblies") or {}), "Missing fittings.assemblies.primary_entry"

    assert sha256(arch / "master.glb") == meta["master_sha256"], "master.glb hash mismatch"
    for role in ("tripo_source", "props", "collision", "doors", "lightmap"):
        assert meta.get(role), f"Missing {role} in source.json"
        assert sha256(Path(meta[role])) == meta[role + "_sha256"], f"Hash mismatch: {role}"

    doors_doc = json.loads(Path(meta["doors"]).read_text(encoding="utf8"))
    doors = doors_doc.get("doors") or []
    assert len(doors) == 4, f"Expected 4 interactive CITYDOR1 doors, got {len(doors)}"
    for d in doors:
        assert sha256(Path(d["glb"])) == d["glb_sha256"], f"Door GLB SHA mismatch: {d['id']}"

    fc = meta.get("furnished_contacts")
    assert fc, "Missing furnished_contacts (run furnished_contacts.py!)"
    assert sha256(arch / "maison.blend") == fc["blend_sha256"], "maison.blend hash mismatch"
    assert fc["lightmap_seams"]["conflicting_texels"] == 0, "Non-zero UV1 conflicts!"
    assert (arch / "lightmap.png").is_file() and (arch / "lightmap_furnished.png").is_file()

    for fname, digest in meta["tools"].items():
        assert sha256(HERE / fname) == digest, f"Stale tool hash for {fname}"

    gp = meta.get("glazing_planarity") or {}
    assert gp.get("quads", 0) > 0 and float(gp.get("max_warp_mm", 999.0)) < 0.5, f"Glazing planarity fail: {gp}"

    rl = meta.get("roof_laminate") or {}
    fields = rl.get("fields") or []
    assert len(fields) == 2, f"Expected 2 twin-dome PV fields, got {len(fields)}"
    preflight = rl.get("preflight_lods") or []
    assert len(preflight) >= 10, f"Expected >= 10 PV preflight records (2x5), got {len(preflight)}"
    min_pv_clr = min(float(rec["clearance_m"]) for rec in preflight)
    assert min_pv_clr >= 0.013, f"PV 5-LOD clearance below 13mm: {min_pv_clr*1000:.2f}mm"

    lm = read_png_rgba(Path(meta["lightmap"]))
    ao_mean = float(lm[:, :, 0].mean() / 255.0)
    sky_mean = float(lm[:, :, 1].mean() / 255.0)
    lamp_p95 = float(np.percentile(lm[:, :, 2], 95) / 255.0)
    contact_px = int((lm[:, :, 3] < 255).sum()) if lm.shape[2] == 4 else 0
    assert lamp_p95 >= 0.20, f"Weak warm dusk LampGI p95={lamp_p95:.3f}"
    assert contact_px > 0, "Missing furnished contact alpha layer in lightmap_furnished.png"

    print(
        f"CONTRACT PASS: id={meta['id']}, tris={meta['triangles']} (<=56000), "
        f"sole_ceramic={cer_nodes}, doors={len(doors)}, pv_fields={len(fields)} "
        f"(min_5lod_clr={min_pv_clr*1000:.1f}mm), props={fc['placements']}, uv1_conflicts=0, "
        f"LM(AO={ao_mean:.2f},Sky={sky_mean:.2f},Lamp95={lamp_p95:.2f},contact_px={contact_px}), "
        f"all {len(meta['tools'])} tool hashes verified!"
    )
    return meta


# ---------------------------------------------------------------------------
# 2. 1:1 Human-Scale, Bounds & Props Audit
# ---------------------------------------------------------------------------
def check_human_scale(arch: Path, meta: dict):
    hs = meta.get("human_scale")
    assert hs, "Missing human_scale block in source.json"

    lo, hi = meta["bounds_z_up"]
    wx, wy, hz = hi[0] - lo[0], hi[1] - lo[1], hi[2]
    assert abs(wx - 36.188) / 36.188 <= 0.03, f"Width {wx:.3f}m drifts >3% from 36.188m"
    assert abs(wy - 19.918) / 19.918 <= 0.03, f"Depth {wy:.3f}m drifts >3% from 19.918m"
    assert 19.30 <= hz <= 19.85, f"Above-grade height {hz:.3f}m outside [19.30, 19.85]m"
    assert -1.82 <= lo[2] <= -1.78, f"Buried masonry plinth lo[2]={lo[2]:.3f}m != -1.80m"

    assert float(hs["floor_to_floor_m"]["1f"]) >= 3.30, f"1F floor-to-floor < 3.30m: {hs['floor_to_floor_m']['1f']}"
    ceilings = hs["ceilings_clear_m"]
    for room, val in ceilings.items():
        assert float(val) >= 2.65, f"Ceiling clearance below 2.65m in {room}: {val:.3f}m"

    assert float(hs["stair_riser_m"]) <= 0.165, f"Stair riser > 0.165m: {hs['stair_riser_m']}"
    tr = hs["threshold_risers_m"]
    assert float(tr["ground_to_step0"]) <= 0.160, f"Step 0 too tall: {tr['ground_to_step0']}m"
    for k, v in tr.items():
        if k != "ground_to_step0":
            assert float(v) <= 0.055, f"Arrival step riser {k}={v:.4f}m > 0.055m"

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
        assert pid != "modern_ceiling_lamp_01", "Use recessed circular LED ceiling halos matching reference"

    print(
        f"HUMAN-SCALE PASS: size={wx:.2f}x{wy:.2f}x{hz:.2f}m (skirt={lo[2]:.2f}m), "
        f"1F_f2f={hs['floor_to_floor_m']['1f']:.2f}m, min_ceil={min(ceilings.values()):.3f}m, "
        f"stair_riser={hs['stair_riser_m']:.4f}m, props={len(placements)} "
        f"(primary={primary_count}, min_sc={min_primary_scale:.2f})"
    )


# ---------------------------------------------------------------------------
# 3. Exact Bidirectional Walkability (incl. 2F Skybridge!), Barriers & 4 Doors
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

    # Hard gate: OMIT `"instances"`, require `"prepend_access": true` on all routes!
    assert "instances" not in spec, "walk_spec.json must OMIT 'instances'!"
    assert all(rt.get("prepend_access") is True for rt in spec["routes"]), "All routes must set prepend_access=true!"

    crossed_skybridge = False
    for route in spec["routes"]:
        pts = route["points"]
        assert pts[0][2] <= 0.160, f"Entry step too tall: {pts[0][2]:.3f}m"
        if any(abs(p[0]) < 0.5 and p[2] > 3.2 for p in pts):
            crossed_skybridge = True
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
            print(f"WALK [{route['name']} {direction:4s}]: pts={len(seq)}, end_z={z_cur:.3f}, "
                  f"max_step={max_step:.3f}m, missing={len(missing)}, wall_hits={len(hits)}")
            assert not missing and not hits and max_step <= 0.165, (
                f"Walk check failed on {route['name']} {direction}: missing={missing[:3]} hits={hits[:3]} step={max_step}"
            )
    assert crossed_skybridge, "walk_spec.json routes must cross the 2F skybridge!"

    for b in spec["barriers"]:
        p0, p1 = b["from"], b["to"]
        blocked = any(
            wall_blocked(wall_tris, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                         p0[1] + (p1[1] - p0[1]) * s / 20.0, p0[2], r=0.28)[0]
            for s in range(1, 21)
        )
        print(f"BARRIER [{b['name']:24s}]: {'BLOCKED (PASS)' if blocked else 'OPEN (FAIL)'}")
        assert blocked, f"Barrier failed: {b['name']}"

    assert len(spec["door_checks"]) == 4, f"Expected 4 door_checks, got {len(spec['door_checks'])}"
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
        print(f"DOOR [{dc['name']:20s}]: open_hits={open_hits}, closed_blk={closed_blk}, dist={dist:.2f}m <= {d['interact_radius']}m")
        assert open_hits == 0 and closed_blk and dist <= d["interact_radius"], f"Door check failed: {dc['name']}"

    print("ALL WALKABILITY (INCL. 2F SKYBRIDGE), BARRIER & 4-DOOR CHECKS PASSED!")


# ---------------------------------------------------------------------------
# 4. Real 5-LOD materials.py + cook.py + check_batch_lods.check_field Audit
# ---------------------------------------------------------------------------
def run_cook_dry_run(arch: Path):
    """Run real `materials.py` -> `cook.py` -> `check_batch_lods.check_field` across ALL 5 LODs (0..4)
    for BOTH PV domes on BOTH v10 (0.045) and v11 (0.06) LOD ladders!"""
    import check_batch_lods as cbl

    meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
    lo, hi = meta["bounds_z_up"]
    spec = meta["roof_laminate"]
    atlas_cache = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/cache")
    atlas_cache.mkdir(parents=True, exist_ok=True)
    seeded = 0
    for seed_cache in (
        Path(r"G:/ExoluneAssets/vague4-aaa-2026-12-15/cache"),
        Path(r"E:/ExoluneAssets/maison-aaa-2026-12-12/cache"),
    ):
        if seed_cache.is_dir():
            for item in seed_cache.glob("*.bc"):
                dst = atlas_cache / item.name
                if not dst.exists():
                    try:
                        shutil.copy2(item, dst)
                        seeded += 1
                    except OSError:
                        pass
    if seeded:
        print(f"Seeded {seeded} pre-compressed BC1/BC5 atlas files into {atlas_cache}", flush=True)

    dry_root = arch / "_dry_cook"
    if dry_root.exists():
        shutil.rmtree(dry_root)
    base_bank = dry_root / "bank_base"
    base_bank.mkdir(parents=True, exist_ok=True)
    base_recipe = dry_root / "recipe_base.json"
    base_overrides = base_bank / "overrides.json"
    base_recipe.write_text(json.dumps({
        "lod_ratios": [1.0, 0.60, 0.30, 0.12, 0.045],
        "assets": [{
            "id": "ribbon_twin_loft",
            "kind": "ribbon_habitat",
            "floors": 6,
            "width": hi[0] - lo[0],
            "depth": hi[1] - lo[1],
            "height": hi[2] - lo[2],
            "generated_source_sha256": meta["master_sha256"],
        }],
    }, indent=2) + "\n", encoding="utf8")
    base_overrides.write_text(json.dumps({"ribbon_twin_loft": str(arch / "master.glb")}, indent=2) + "\n", encoding="utf8")

    print("=== DRY COOK 1/3: materials.py (shared across v10 & v11 ladders) ===", flush=True)
    subprocess.run([
        sys.executable, str(HERE / "materials.py"),
        "--recipe", str(base_recipe), "--sources", str(arch.parent),
        "--out", str(base_bank), "--overrides", str(base_overrides),
        "--atlas-cache", str(atlas_cache),
    ], check=True)

    for ladder_name, ratios in (
        ("v10", [1.0, 0.60, 0.30, 0.12, 0.045]),
        ("v11", [1.0, 0.55, 0.30, 0.14, 0.060]),
    ):
        bank_dir = dry_root / f"bank_{ladder_name}"
        bank_dir.mkdir(parents=True, exist_ok=True)
        for fn in ("materials.json", "overrides.json"):
            shutil.copy2(base_bank / fn, bank_dir / fn)
        recipe_path = dry_root / f"recipe_{ladder_name}.json"
        recipe = {
            "lod_ratios": ratios,
            "assets": [{
                "id": "ribbon_twin_loft",
                "kind": "ribbon_habitat",
                "floors": 6,
                "width": hi[0] - lo[0],
                "depth": hi[1] - lo[1],
                "height": hi[2] - lo[2],
                "generated_source_sha256": meta["master_sha256"],
            }],
        }
        recipe_path.write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf8")

        print(f"=== DRY COOK [{ladder_name}] 2/3: cook.py ===", flush=True)
        subprocess.run(
            [str(BLENDER_EXE), "-b", "-t", "4", "--factory-startup", "--python-exit-code", "1",
             "-P", str(HERE / "cook.py"), "--",
             "--recipe", str(recipe_path), "--sources", str(arch.parent), "--out", str(bank_dir)],
            check=True,
        )
        lib = json.loads((bank_dir / "library.json").read_text(encoding="utf8"))
        m = next(x for x in lib["models"] if x["id"] == "ribbon_twin_loft")
        lods = [lv["triangles"] for lv in m["levels"]]
        fbs = [lv.get("fallback") for lv in m["levels"] if lv.get("fallback")]
        print(f"DRY COOK [{ladder_name}] LODS: {lods}, fallbacks={len(fbs)}, doors_bin={(bank_dir / 'doors.bin').exists()}", flush=True)
        assert len(lods) == 5 and not fbs, f"Unexpected LOD count or fallback: {lods} / {fbs}"

        print(f"=== DRY COOK [{ladder_name}] 3/3: check_batch_lods.check_field (ALL 5 LODs x BOTH PV domes) ===", flush=True)
        mats = json.loads((bank_dir / "materials.json").read_text(encoding="utf8"))
        lib_path = bank_dir / "library.bin"
        with lib_path.open("rb") as f:
            tag, ver, _, _, nv, ni = struct.unpack("<8s5I", f.read(28))
            assert tag == b"CITYLIB1" and ver == 5
        off = lib_path.stat().st_size - ni * 4 - nv * 48
        verts = np.memmap(lib_path, dtype="<f4", mode="r", offset=off, shape=(nv, 12))
        inds = np.memmap(lib_path, dtype="<u4", mode="r", offset=off + nv * 48, shape=(ni,))
        _, levels = cbl.read_model_levels(bank_dir, lib, mats, verts, inds, arch / "master.glb", spec)
        pv_errors = 0
        for lvl_i, (panels, frames, roof) in enumerate(levels):
            for fi, p_arr, f_arr in cbl.assign_fields(panels, frames, spec["fields"]):
                rep = cbl.check_field(p_arr, f_arr, roof, spec["fields"][fi])
                clr = rep.get("min_roof_clearance_z_mm") or 0.0
                skirt = rep.get("sampled_skirt_z_mm")
                ok = (
                    bool(rep["passed"])
                    and rep["exposed_skirt"] is False
                    and skirt is not None and skirt < 0.0
                    and rep["roof_crossings"] == 0
                    and rep["frame_crossings"] == 0
                    and rep["frame_self_crossings"] == 0
                    and rep["unmatched_edges"] == 0
                    and clr >= 12.995  # exact 13.0 mm roof_laminate clamp within float32 vertex quantization (0.002 mm)
                )
                if not ok:
                    pv_errors += 1
                print(
                    f"  [{ladder_name}] PV LOD{lvl_i} field={fi} ({spec['fields'][fi].get('name')}): "
                    f"passed={ok} min_dz={clr:.2f}mm skirt={skirt}mm exposed={rep['exposed_skirt']} "
                    f"cuts={rep['roof_crossings']} unmatched={rep['unmatched_edges']}",
                    flush=True,
                )
        assert pv_errors == 0, f"PV 5-LOD audit [{ladder_name}] failed with {pv_errors} errors!"
    shutil.rmtree(dry_root, ignore_errors=True)

    print("DRY COOK & 5-LOD PV AUDIT: 20/20 FIELDxLOD PASS (v10 + v11, 0 ERRORS, 0 FALLBACKS, NEGATIVE SKIRT AT LOD4)!", flush=True)


# ---------------------------------------------------------------------------
# 5. Cycles OPTIX BEFORE/AFTER + Dusk + 2F Skybridge `review.png` Renderer
# ---------------------------------------------------------------------------
def render_proof_sheet(arch: Path, out_sheet: Path, samples: int = 48, panel_w: int = 960, panel_h: int = 540):
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
    import build_ribbon_twin_loft as brt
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
            scene.cycles.device = "GPU" if any(d.use for d in prefs.devices) else "CPU"
        except Exception:
            scene.cycles.device = "CPU"
        scene.cycles.samples = smp
        scene.cycles.use_denoising = True
        if hasattr(scene.cycles, "denoiser"):
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = False
        if hasattr(scene.cycles, "use_tiling"):
            scene.cycles.use_tiling = True
            scene.cycles.tile_size = 512
        scene.render.use_simplify = True
        if hasattr(scene.cycles, "texture_limit_render"):
            scene.cycles.texture_limit_render = "1024"
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 8
        scene.cycles.transparent_max_bounces = 10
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
        ramp.color_ramp.elements[0].color = (0.055, 0.088, 0.032, 1.0)
        ramp.color_ramp.elements[1].position = 0.76
        ramp.color_ramp.elements[1].color = (0.145, 0.195, 0.062, 1.0)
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
        cam_data.clip_end = 500.0
        cam = bpy.data.objects.new("_ProofCam", cam_data)
        scene.collection.objects.link(cam)
        cam.location = Vector(pos)
        direction = Vector(target) - Vector(pos)
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.camera = cam
        sky.sun_elevation = math.radians(elev)
        sky.sun_rotation = math.radians(rot)
        bg.inputs["Strength"].default_value = 0.30 if elev < 5.0 else 0.92
        scene.view_settings.exposure = exp
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(cam, do_unlink=True)
        bpy.data.cameras.remove(cam_data)

    with brt.gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-twin-loft"):
        # --- Pass A: Render BEFORE (Legacy Tripo delivery-04 GLB) ---
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(LEGACY_COOKED_GLB))
        scene = bpy.context.scene
        setup_cycles(scene, panel_w, panel_h, max(28, samples // 2))
        sky, bg = make_sky_and_ground(scene)
        p_before = proof_dir / "01_before_legacy.png"
        render_cam(scene, sky, bg, p_before, (-6.0, -56.0, 12.2), (0.0, 0.0, 9.6), 36, 28, 148, -1.45)

        # --- Pass B: Open AFTER furnished `maison.blend` + import 4 interactive doors ---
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
                slide = Vector(d["slide"]) * 0.22
                M = Matrix.Translation(piv + slide) @ Matrix.Rotation(yaw, 4, "Z")
            for o in new_m:
                o.matrix_world = M @ o.matrix_world

        # Apply crisp 8x8 monocrystalline PV cell pattern & thin-pane Fresnel glass
        solar = bpy.data.materials.get("solar")
        if solar and solar.node_tree:
            nt = solar.node_tree
            bs = nt.nodes.get("Principled BSDF")
            if bs:
                tex = nt.nodes.new("ShaderNodeTexImage")
                tex.image = rf.pv_cells()
                nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
                bs.inputs["Metallic"].default_value = 0.35
                bs.inputs["Roughness"].default_value = 0.18
                if "Coat Weight" in bs.inputs:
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
                    if "Transmission Weight" in bs.inputs:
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

        # Warm photometric interior lighting across ALL 6 FLOORS + ALL 3 SKYBRIDGES + pier sconces!
        for lvl_idx, zf in enumerate(brt.FLOOR_Z):
            zl = zf + 2.38
            pts_l = [(-10.1, -3.5, 360.0), (-10.1, 3.5, 300.0), (10.1, -3.5, 360.0), (10.1, 3.5, 300.0)]
            if lvl_idx in brt.SKYBRIDGE_LEVELS:
                pts_l.append((0.0, 0.0, 340.0))
            for pi, (lx, ly, watts) in enumerate(pts_l):
                ld = bpy.data.lights.new(f"_RL_L{lvl_idx+1}_{pi}", "POINT")
                ld.energy = watts
                ld.shadow_soft_size = 0.78
                ld.color = (1.0, 0.68, 0.34)
                lo = bpy.data.objects.new(ld.name, ld)
                lo.location = (lx, ly, zl)
                lo.visible_glossy = False
                lo.visible_transmission = False
                scene.collection.objects.link(lo)
        for sx in (-3.95, 3.95):
            ld = bpy.data.lights.new(f"_Sconce_{sx:+.1f}", "POINT")
            ld.energy = 120.0
            ld.shadow_soft_size = 0.22
            ld.color = (1.0, 0.66, 0.30)
            lo = bpy.data.objects.new(ld.name, ld)
            lo.location = (sx, -8.55, 1.95)
            lo.visible_glossy = False
            lo.visible_transmission = False
            scene.collection.objects.link(lo)

        eye_1f = round(brt.FLOOR_Z[0] + 1.68, 3)  # 1.940 m
        eye_2f = round(brt.FLOOR_Z[1] + 1.68, 3)  # 5.260 m

        views = [
            ("02_after_front_day.png",  (-3.5, -56.0, 11.5), (0.0, 0.0, 9.6),         36, 28.0, 148.0, -1.45),
            ("03_after_rear_pv.png",    (22.0,  52.0, 30.0), (0.0, 0.0, 10.6),        36, 30.0,  34.0, -1.45),
            ("04_after_front_dusk.png", ( 0.0, -56.5, 10.8), (0.0, 0.0, 9.6),         36,  1.6, 152.0,  0.18),
            ("05_interior_1f_east.png", ( 8.8,  -6.4, eye_1f), (11.8, -1.2, eye_1f - 0.12), 20, 24.0, 148.0, -0.35),
            ("06_interior_2f_bridge.png", (4.5, -0.9, eye_2f), (-4.5, 0.2, eye_2f - 0.15), 22, 24.0, 148.0, -0.30),
        ]
        rendered = [p_before]
        for fname, pos, tgt, lens, elev, rot, exp in views:
            out_p = proof_dir / fname
            render_cam(scene, sky, bg, out_p, pos, tgt, lens, elev, rot, exp)
            rendered.append(out_p)

    # Assemble crisp 3x2 labeled contact sheet (`review.png`)
    labels = [
        "BEFORE (Legacy Tripo delivery-04)",
        "AFTER · Hero Front Day (Twin Towers, 3 Skybridges, S-Ribbons & PV)",
        "AFTER · Rear 3/4 & Twin Solar PV Domes (SOLE Ceramic)",
        "AFTER · Hero Front Dusk (6-Floor + 3-Skybridge Ring Glow)",
        "AFTER · Interior 1F East Dining Lobby (Eye=1.68m)",
        "AFTER · Interior 2F Walkable Glazed Skybridge (Eye=1.68m)",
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
        "    bg = (112, 34, 34) if 'BEFORE' in title else (24, 42, 46)\n"
        "    draw.rectangle([x0, y0, x0 + pw, y0 + bh], fill=bg)\n"
        "    draw.text((x0 + 14, y0 + 8), title, fill=(244, 238, 224), font=font)\n"
        "    sheet.paste(im, (x0, y0 + bh))\n"
        "sheet.save(spec['out'], optimize=True)\n"
        "print('SAVED REVIEW SHEET:', spec['out'], sheet.size, flush=True)\n"
    )
    subprocess.run(["python", "-c", compose_code, str(spec_path)], check=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("arch_pos", nargs="?", type=Path, help="Architecture output folder (for Python audit mode)")
    p.add_argument("--arch", type=Path, help="Architecture output folder")
    p.add_argument("--cook-dry-run", action="store_true", help="Run real 5-LOD materials.py + cook.py + check_batch_lods.check_field audit")
    p.add_argument("--proof", action="store_true", help="Render Cycles OPTIX review.png contact sheet (in Blender)")
    p.add_argument("--out-sheet", type=Path, help="Output PNG path for review.png")
    p.add_argument("--samples", type=int, default=48)
    a = p.parse_args(argv)

    arch = (a.arch or a.arch_pos)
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
