"""Comprehensive pre-handoff contract, SOLE-ceramic, 3-field x 5-LOD PV (`check_batch_lods.check_field`),
glazing planarity, 1:1 human-scale & ceiling-lamp clearance, 4 interactive `CITYDOR1` door,
bidirectional walkability (including 2F Skybridge), optional real 5-LOD dry-cook verifier,
and Cycles OPTIX 3x2 `review.png` proof contact-sheet renderer for `ribbon_crown` (Lot C2b).

Usage:
  1. Full audit (in Blender, auditing `maison.blend` + `source.json` + all 15 PV field x LODs):
       blender -b -t 6 --python-exit-code 1 -P tools/city/check_ribbon_crown.py -- ^
           --arch G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_crown [--cook-dry-run]
  2. Render 3x2 Cycles OPTIX `review.png` (serialized via shared `gpu.lock`):
       blender -b -t 6 --python-exit-code 1 -P tools/city/check_ribbon_crown.py -- ^
           --arch G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_crown --render-review --samples 40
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
if Path(r"E:/ExoluneTools/city-python").is_dir():
    sys.path.append(r"E:/ExoluneTools/city-python")

EXPECTED_TRIPO_SHA = "5baa522196d49c966fd56a4b8bfec2c4a30f03d5133d2f9bbebc492ce65c481b"
LEGACY_GLB_DEFAULT = Path(r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-03/models/ribbon_crown/master.glb")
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

TABLE_PROPS = {
    "custom_dining_table",
    "coffee_table_round_01",
    "modern_coffee_table_01",
    "custom_terrace_set",
    "outdoor_bistro_set",
    "side_table_01",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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
# 1. Contract, Provenance, Fittings, Lightmap, & Tool Hash Audit
# ---------------------------------------------------------------------------
def check_contract(arch: Path) -> dict:
    meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
    assert meta["id"] == "ribbon_crown", f"Wrong id: {meta['id']}"
    assert meta["kind"] == "ribbon_habitat" and meta["floors"] == 7
    assert meta["tripo_source_sha256"] == EXPECTED_TRIPO_SHA, "Tripo draft SHA mismatch!"
    assert meta["triangles"] <= 56000, f"LOD0 exceeds <=56,000 budget: {meta['triangles']}"
    assert meta["art_accepted"] is False and meta["performance_accepted"] is False

    # Bounds verification: X [-22.27, +22.27], Y [-17.97, +17.99], Z [-1.80, ~24.00]
    lo, hi = meta["bounds_z_up"]
    dx, dy, hz = hi[0] - lo[0], hi[1] - lo[1], hi[2]
    assert abs(lo[0] + 22.27) <= 0.35 and abs(hi[0] - 22.27) <= 0.35, f"X bounds drift: {lo[0]}..{hi[0]}"
    assert abs(lo[1] + 17.97) <= 0.35 and abs(hi[1] - 17.99) <= 0.35, f"Y bounds drift: {lo[1]}..{hi[1]}"
    assert -1.82 <= lo[2] <= -1.78, f"Buried plinth lo[2]={lo[2]} != -1.80"
    assert 23.40 <= hz <= 24.15, f"Above-grade height {hz:.3f}m outside target ~24.0 m"

    # Fittings: -Y front entrance + door/threshold/handle + assemblies.primary_entry
    fit = meta["fittings"]
    assert fit["approach_clear"] is True
    assert len(fit["primary_entries"]) >= 1
    assert float(fit["primary_entries"][0][1]) < -10.0, f"Primary entry not on -Y front facade: {fit['primary_entries']}"
    for req in ("door", "threshold", "handle"):
        assert fit["parts"].get(req, 0) >= 1, f"Missing fitting part {req}"
    assert fit.get("assemblies", {}).get("primary_entry"), "Missing assemblies.primary_entry"

    assert sha256_file(arch / "master.glb") == meta["master_sha256"], "master.glb SHA mismatch"
    for role in ("tripo_source", "props", "collision", "doors", "lightmap"):
        assert meta.get(role), f"Missing {role} in source.json"
        assert sha256_file(Path(meta[role])) == meta[role + "_sha256"], f"Hash mismatch: {role}"

    doors_doc = json.loads(Path(meta["doors"]).read_text(encoding="utf8"))
    doors = doors_doc.get("doors") or []
    assert len(doors) == 4, f"Expected 4 interactive CITYDOR1 doors, got {len(doors)}"
    for d in doors:
        assert sha256_file(Path(d["glb"])) == d["glb_sha256"], f"Door GLB SHA mismatch: {d['id']}"
        h = d["z_range"][1] - d["z_range"][0]
        assert 2.15 <= h <= 2.40, f"Door {d['id']} height {h:.3f} m outside [2.15, 2.40]"

    fc = meta.get("furnished_contacts")
    assert fc, "Missing furnished_contacts (run furnished_contacts.py!)"
    assert sha256_file(arch / "maison.blend") == fc["blend_sha256"], "maison.blend SHA mismatch"
    assert fc["lightmap_seams"]["conflicting_texels"] == 0, "Non-zero UV1 conflicts!"
    assert (arch / "lightmap.png").is_file() and (arch / "lightmap_furnished.png").is_file()

    for fname, digest in meta["tools"].items():
        assert sha256_file(HERE / fname) == digest, f"Stale tool hash for {fname}"

    lm = read_png_rgba(Path(meta["lightmap"]))
    ao_mean = float(lm[:, :, 0].mean() / 255.0)
    sky_mean = float(lm[:, :, 1].mean() / 255.0)
    lamp_p95 = float(np.percentile(lm[:, :, 2], 95) / 255.0)
    assert lamp_p95 >= 0.20, f"Weak dusk LampGI p95={lamp_p95:.3f}"

    print(
        f"CONTRACT PASS: id={meta['id']}, floors={meta['floors']}, tris={meta['triangles']}, "
        f"size={dx:.2f}x{dy:.2f}x{hz:.2f}m (plinth={lo[2]:.2f}m), doors={len(doors)}, "
        f"props={fc['placements']}, uv1_conflicts=0, "
        f"LM(AO={ao_mean:.2f},Sky={sky_mean:.2f},Lamp95={lamp_p95:.2f})",
        flush=True,
    )
    return meta


# ---------------------------------------------------------------------------
# 2. SOLE `ceramic` User, Glazing Planarity, & 3-Field x 5-LOD PV Audit
#    (Runs `check_batch_lods.check_field` across LOD 0..4!)
# ---------------------------------------------------------------------------
def check_blender_shell_glass_pv_and_scale(arch: Path, meta: dict):
    import bmesh
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    import build_ribbon_crown as brc
    import check_batch_lods as cbl
    import furnished_contacts
    import roof_laminate
    import surface_contacts

    bpy.ops.wm.open_mainfile(filepath=str(arch / "maison.blend"))
    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]

    # A. SOLE `ceramic` material user = Ribbon_Crown_Roof_Shell (watertight, 0 non-manifold, 0 boundary!)
    ceramic_users = [
        o.name for o in arch_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    assert ceramic_users == ["Ribbon_Crown_Roof_Shell"], f"SOLE ceramic violated: {ceramic_users}"
    shell_obj = bpy.data.objects["Ribbon_Crown_Roof_Shell"]
    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    nonman = sum(1 for e in bm.edges if not e.is_manifold)
    bound = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()
    assert nonman == 0 and bound == 0, f"Roof shell not watertight: nonmanifold={nonman} boundary={bound}"
    print(f"SOLE CERAMIC PASS: {ceramic_users[0]} watertight (0 nonmanifold, 0 boundary)", flush=True)

    # B. Glazing planarity (strictly planar arch_glass quads < 0.5 mm warp)
    max_warp_mm = 0.0
    glass_quads = 0
    for gname in ("architectural_glass", "staircase_glass", "oculus_glass_ring"):
        go = bpy.data.objects.get(gname)
        if not go:
            continue
        mesh = go.data
        for poly in mesh.polygons:
            if len(poly.vertices) == 4:
                glass_quads += 1
                pts = [mesh.vertices[vi].co for vi in poly.vertices]
                n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
                if n.length > 1e-8:
                    n.normalize()
                    max_warp_mm = max(max_warp_mm, abs((pts[3] - pts[0]).dot(n)) * 1000.0)
    assert glass_quads > 0 and max_warp_mm < 0.5, f"Non-planar glazing: {max_warp_mm:.4f} mm"
    print(f"GLAZING PLANARITY PASS: {glass_quads} quads, max_warp={max_warp_mm:.4f} mm", flush=True)

    # C. 3-Field x 5-LOD PV Audit using exact `check_batch_lods.check_field` across LOD 0..4!
    #    Verifies BOTH production recipe ratios [1.0, 0.60, 0.30, 0.12, 0.045] AND [1.0, 0.55, 0.30, 0.14, 0.06]!
    spec = meta["roof_laminate"]
    fields = spec["fields"]
    assert len(fields) == 3, f"Expected 3 PV fields, got {len(fields)}"
    for ratio_label, ratios in [
        ("recipe", [1.0, 0.60, 0.30, 0.12, 0.045]),
        ("alt",    [1.0, 0.55, 0.30, 0.14, 0.060]),
    ]:
        min_clr_all = 999.0
        lod4_max_skirt = -999.0
        for level, ratio in enumerate(ratios):
            dup = shell_obj.copy()
            dup.data = shell_obj.data.copy()
            bpy.context.collection.objects.link(dup)
            if ratio < 1.0:
                bpy.context.view_layer.objects.active = dup
                wm = dup.modifiers.new("W", "WELD")
                wm.merge_threshold = 1e-6
                bpy.ops.object.modifier_apply(modifier=wm.name)
                dm = dup.modifiers.new("D", "DECIMATE")
                dm.ratio = ratio
                dm.use_collapse_triangulate = True
                bpy.ops.object.modifier_apply(modifier=dm.name)
            dup.data.calc_loop_triangles()
            xyz = np.asarray([v.co[:] for v in dup.data.vertices], dtype="f8")
            faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles], dtype="i4")
            roof_tris = xyz[faces]
            roof = surface_contacts.upward_triangles(roof_tris.reshape(-1, 3))
            tree = roof_laminate.roof_surface(roof_tris.reshape(-1, 3))
            for field in fields:
                fname = field.get("name", "?")
                panel, glass, rim, rep = roof_laminate.construct(field, level, tree, roof)
                cf = cbl.check_field(panel[glass].astype("f8"), panel[rim].astype("f8"), roof_tris, field)
                clr_mm = float(cf.get("min_roof_clearance_z_mm") or 0.0)
                skirt_mm = float(cf.get("sampled_skirt_z_mm") if cf.get("sampled_skirt_z_mm") is not None else 999.0)
                min_clr_all = min(min_clr_all, clr_mm)
                if level == 4:
                    lod4_max_skirt = max(lod4_max_skirt, skirt_mm)
                assert cf["passed"] is True, f"PV {fname} LOD{level} ({ratio_label}) check_field FAIL: {cf}"
                assert cf["exposed_skirt"] is False, f"PV {fname} LOD{level} exposed_skirt=True!"
                assert cf["roof_crossings"] == 0 and cf["frame_crossings"] == 0, f"PV {fname} LOD{level} crossings!"
                assert cf["unmatched_edges"] == 0, f"PV {fname} LOD{level} unmatched edges!"
                assert clr_mm >= 13.0, f"PV {fname} LOD{level} clearance {clr_mm:.2f} mm < 13.0 mm!"
                if level == 4:
                    assert skirt_mm < 0.0, f"PV {fname} LOD4 skirt not negative: {skirt_mm:.3f} mm"
            bpy.data.objects.remove(dup, do_unlink=True)
        print(
            f"PV 5-LOD PASS [{ratio_label}]: 15/15 field x LOD passed, "
            f"min_clearance={min_clr_all:.2f}mm >= 13.0mm, LOD4 max_skirt={lod4_max_skirt:.2f}mm < 0!",
            flush=True,
        )

    # D. 1:1 Human-Scale, Props Count [130, 185], Primary Scale >= 0.95, & Ceiling Lamp Clearances!
    hs = meta["human_scale"]
    for room, val in hs["ceilings_clear_m"].items():
        min_req = 3.50 if room.startswith("l1_") else 2.65
        assert float(val) >= min_req, f"Ceiling clearance {val:.3f}m < {min_req}m in {room}"
    assert float(hs["stair_risers_m"]["flight_1"]) <= 0.165, f"Stair riser > 0.165m: {hs['stair_risers_m']}"
    tr = hs["threshold_risers_m"]
    assert float(tr["ground_to_step0"]) <= 0.160
    for k, v in tr.items():
        if k != "ground_to_step0":
            assert float(v) <= 0.055, f"Threshold step riser {k}={v} > 0.055m"

    props_doc = json.loads(Path(meta["props"]).read_text(encoding="utf8"))
    placements = props_doc["placements"]
    assert 130 <= len(placements) <= 185, f"Prop count {len(placements)} outside [130, 185]"
    prim_scales = []
    lamp_reports = []
    inst_objs = {}
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and o.name.startswith("prop_"):
            idx = int(o.name.split("_")[1])
            inst_objs.setdefault(idx, []).append(o)

    import check_batch_walk as cbw
    arch_tris_all = []
    for ao in arch_objs:
        av, af = furnished_contacts.mesh_arrays(ao)
        if len(af):
            arch_tris_all.append(av[af].astype("f8"))
    arch_mtris = np.concatenate(arch_tris_all, axis=0)

    for idx, item in enumerate(placements):
        pid, sc = item["prop"], float(item["scale"])
        if pid in PRIMARY_FURNITURE_PROPS:
            prim_scales.append(sc)
            assert sc >= 0.95, f"Undersized primary furniture {pid}: scale={sc} < 0.95"
        if pid == "modern_ceiling_lamp_01":
            pts = np.concatenate([furnished_contacts.mesh_arrays(o)[0] for o in inst_objs[idx]], axis=0)
            z_bot, z_top = float(pts[:, 2].min()), float(pts[:, 2].max())
            lx, ly = float(item["pos"][0]), float(item["pos"][1])
            mhits = cbw._vertical_ray_hits(arch_mtris, lx, ly)
            above_head = [z for z, _ in mhits if z > brc.FLOOR_Z[0] + 1.80]
            ceil_z = min(above_head) if above_head else brc.CEIL_Z[0]
            clear_m = z_bot - brc.FLOOR_Z[0]
            top_margin_m = brc.FLOOR_Z[1] - z_top
            attached_gap_m = abs(z_top - ceil_z)
            assert clear_m >= 2.25, f"Ceiling lamp [{idx}] clearance {clear_m:.3f}m < 2.25m"
            assert top_margin_m >= 0.08, f"Ceiling lamp [{idx}] top_margin {top_margin_m:.3f}m < 0.08m"
            assert z_top >= ceil_z - 0.05 and attached_gap_m <= 0.03, (
                f"Ceiling lamp [{idx}] detached from soffit: z_top={z_top:.4f} vs ceil_z={ceil_z:.4f} (gap={attached_gap_m:.4f}m)"
            )
            lamp_reports.append((idx, round(clear_m, 3), round(top_margin_m, 3), round(attached_gap_m, 4)))

    print(
        f"HUMAN-SCALE PASS: 1F_clear={hs['ceilings_clear_m']['l1_central_lobby']:.3f}m, "
        f"min_upper_clear={min(hs['ceilings_clear_m'].values()):.3f}m, "
        f"stair_rise={hs['stair_risers_m']['flight_1']:.4f}m, "
        f"props={len(placements)} (primary={len(prim_scales)}, min_sc={min(prim_scales):.2f}), "
        f"lamps={lamp_reports}",
        flush=True,
    )


# ---------------------------------------------------------------------------
# 3. Exact Bidirectional Walkability, `prepend_access: true`, OMIT "instances",
#    Barriers, & 4 Interactive Doors Verification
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

    assert "instances" not in spec, 'walk_spec.json MUST OMIT "instances"!'
    assert spec.get("prepend_access") is True, 'walk_spec.json must have "prepend_access": true'
    assert all(rt.get("prepend_access") is True for rt in spec["routes"]), "Every route must have prepend_access: true"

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
            print(f"WALK [{route['name']} {direction:4s}]: pts={len(seq)}, end_z={z_cur:.3f}, "
                  f"max_step={max_step:.3f}m, missing={len(missing)}, wall_hits={len(hits)}", flush=True)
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
        print(f"BARRIER [{b['name']:24s}]: {'BLOCKED (PASS)' if blocked else 'OPEN (FAIL)'}", flush=True)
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
        print(f"DOOR [{dc['name']:22s}]: open_hits={open_hits}, closed_blk={closed_blk}, dist={dist:.2f}m <= {d['interact_radius']}m", flush=True)
        assert open_hits == 0 and closed_blk and dist <= d["interact_radius"], f"Door check failed: {dc['name']}"

    print("ALL WALKABILITY, BARRIER, & 4-DOOR CHECKS PASSED!", flush=True)


# ---------------------------------------------------------------------------
# 4. Real 5-LOD `materials.py` + `cook.py` + `check_batch_lods.py` Dry-Run
# ---------------------------------------------------------------------------
def run_cook_dry_run(arch: Path):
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
        "lod_ratios": [1.0, 0.60, 0.30, 0.12, 0.045],
        "assets": [{
            "id": "ribbon_crown",
            "kind": "ribbon_habitat",
            "floors": 7,
            "width": hi[0] - lo[0],
            "depth": hi[1] - lo[1],
            "height": hi[2] - lo[2],
            "generated_source_sha256": meta["master_sha256"],
        }],
    }
    recipe_path.write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf8")
    overrides_path.write_text(json.dumps({"ribbon_crown": str(arch / "master.glb")}, indent=2) + "\n", encoding="utf8")

    print("=== DRY COOK 1/3: materials.py ===", flush=True)
    mat_cmd = [
        "python", str(HERE / "materials.py"),
        "--recipe", str(recipe_path), "--sources", str(arch.parent),
        "--out", str(bank_dir), "--overrides", str(overrides_path),
    ]
    atlas_cache = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/cache")
    atlas_cache.mkdir(parents=True, exist_ok=True)
    mat_cmd.extend(["--atlas-cache", str(atlas_cache)])
    subprocess.run(mat_cmd, check=True)

    print("=== DRY COOK 2/3: cook.py (5 LODs + PV refit + 4 doors + props) ===", flush=True)
    subprocess.run(
        [str(BLENDER_EXE), "-b", "-t", "6", "--python-exit-code", "1",
         "-P", str(HERE / "cook.py"), "--",
         "--recipe", str(recipe_path), "--sources", str(arch.parent), "--out", str(bank_dir)],
        check=True,
    )
    lib = json.loads((bank_dir / "library.json").read_text(encoding="utf8"))
    m = next(x for x in lib["models"] if x["id"] == "ribbon_crown")
    lods = [lv["triangles"] for lv in m["levels"]]
    fbs = [lv.get("fallback") for lv in m["levels"] if lv.get("fallback")]
    print(f"DRY COOK LODS: {lods}, fallbacks={len(fbs)}, doors_bin={(bank_dir / 'doors.bin').exists()}", flush=True)
    assert len(lods) == 5 and not fbs, f"Unexpected LOD count or fallback: {lods} / {fbs}"

    print("=== DRY COOK 3/3: check_batch_lods.py (real CITYLIB1 5-LOD PV audit) ===", flush=True)
    subprocess.run(
        ["python", str(HERE / "check_batch_lods.py"), str(bank_dir),
         "--models", "ribbon_crown", "--no-shell-regression"],
        check=True,
    )
    shutil.rmtree(dry_dir, ignore_errors=True)
    print("REAL 5-LOD DRY COOK & CITYLIB1 PV AUDIT PASSED (0 ERRORS, 0 FALLBACKS)!", flush=True)


# ---------------------------------------------------------------------------
# 5. Cycles OPTIX 3x2 `review.png` Proof Contact-Sheet Renderer
# ---------------------------------------------------------------------------
def render_review_sheet(arch: Path, out_sheet: Path, samples: int = 40, panel_w: int = 800, panel_h: int = 450):
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
    import build_ribbon_crown as brc
    import review_furnished as rf

    proof_dir = arch / "_review"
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
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = False
        scene.render.use_simplify = True
        if hasattr(scene.cycles, "texture_limit_render"):
            scene.cycles.texture_limit_render = "1024"
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 3
        scene.cycles.glossy_bounces = 3
        scene.cycles.transmission_bounces = 6
        scene.cycles.transparent_max_bounces = 8
        scene.cycles.sample_clamp_indirect = 7.0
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
        bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=200.0)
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
        ramp.color_ramp.elements[0].color = (0.052, 0.088, 0.030, 1.0)
        ramp.color_ramp.elements[1].position = 0.76
        ramp.color_ramp.elements[1].color = (0.148, 0.198, 0.062, 1.0)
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
        cam.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        scene.camera = cam
        sky.sun_elevation = math.radians(elev)
        sky.sun_rotation = math.radians(rot)
        bg.inputs["Strength"].default_value = 0.30 if elev < 5.0 else 0.92
        scene.view_settings.exposure = exp
        scene.render.filepath = str(path)
        try:
            bpy.ops.render.render(write_still=True)
        except RuntimeError as exc:
            if scene.cycles.device != "CPU":
                print(f"  [Cycles GPU OOM -> CPU fallback] {exc}", flush=True)
                scene.cycles.device = "CPU"
                bpy.ops.render.render(write_still=True)
            else:
                raise
        bpy.data.objects.remove(cam, do_unlink=True)
        bpy.data.cameras.remove(cam_data)

    with brc.gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-crown"):
        # Pass A: BEFORE Legacy Tripo
        p_before = proof_dir / "01_before_legacy.png"
        if LEGACY_GLB_DEFAULT.is_file():
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.import_scene.gltf(filepath=str(LEGACY_GLB_DEFAULT))
            scene = bpy.context.scene
            setup_cycles(scene, panel_w, panel_h, max(20, samples // 2))
            sky, bg = make_sky_and_ground(scene)
            render_cam(scene, sky, bg, p_before, (0.0, -60.0, 10.5), (0.0, 0.0, 10.2), 36, 25.0, 148.0, -1.45)

        # Pass B: AFTER furnished `maison.blend` + all 4 interactive doors + crisp PV & Fresnel glass!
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
                yaw = math.radians(d["closed_yaw_deg"] + (0.15 * d["swing_deg"] if d["id"] == "main_entry" else 0.0))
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
                mul.inputs["B"].default_value = (0.12, 0.42, 0.98, 1.0)
                nt.links.new(tex.outputs["Color"], mul.inputs["A"])
                nt.links.new(mul.outputs["Result"], bs.inputs["Base Color"])
                bs.inputs["Metallic"].default_value = 0.38
                bs.inputs["Roughness"].default_value = 0.16
                if "Coat Weight" in bs.inputs:
                    bs.inputs["Coat Weight"].default_value = 0.32
                    bs.inputs["Coat Roughness"].default_value = 0.10

        for m in bpy.data.materials:
            if not m.node_tree:
                continue
            if m.name.startswith("arch_glass") or m.get("city_material") == "arch_glass":
                nt = m.node_tree
                bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
                out_n = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
                if bs and out_n:
                    bs.inputs["Base Color"].default_value = (0.86, 0.94, 0.96, 1.0)
                    bs.inputs["Alpha"].default_value = 1.0
                    if "Transmission Weight" in bs.inputs:
                        bs.inputs["Transmission Weight"].default_value = 0.0
                    bs.inputs["Roughness"].default_value = 0.025
                    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
                    tr.inputs[0].default_value = (0.93, 0.975, 0.985, 1.0)
                    lw = nt.nodes.new("ShaderNodeLayerWeight")
                    lw.inputs["Blend"].default_value = 0.15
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

        # Warm photometric architectural lighting across all 7 floors!
        for lvl_i, zf in enumerate(brc.FLOOR_Z):
            zl = zf + (2.75 if lvl_i == 0 else 2.25)
            pts_l = [(brc.TOWER_C.x - 0.5, brc.TOWER_C.y - 2.6, 520.0)]
            if lvl_i == 0:
                pts_l.extend([(0.0, -5.8, 560.0), (-14.3, -2.5, 540.0), (14.1, -2.2, 540.0)])
            else:
                if lvl_i <= 3:
                    pts_l.append((brc.LEFT_C.x, brc.LEFT_C.y - 2.8, 460.0))
                if lvl_i <= 4:
                    pts_l.append((brc.RIGHT_C.x, brc.RIGHT_C.y - 2.4, 460.0))
            for pi, (lx, ly, watts) in enumerate(pts_l):
                ld = bpy.data.lights.new(f"_RL_L{lvl_i + 1}_{pi}", "POINT")
                ld.energy = watts
                ld.shadow_soft_size = 0.85
                ld.color = (1.0, 0.68, 0.34)
                lo = bpy.data.objects.new(ld.name, ld)
                lo.location = (lx, ly, zl)
                lo.visible_glossy = False
                lo.visible_transmission = False
                scene.collection.objects.link(lo)

        eye_l1 = round(brc.FLOOR_Z[0] + 1.68, 3)  # 2.026 m
        eye_l2 = round(brc.FLOOR_Z[1] + 1.68, 3)  # 5.906 m
        yc_s2 = brc.sky2_mid_y(-4.5)

        views = [
            ("02_after_day.png",      (0.0, -60.0, 10.5),   (0.0, 0.0, 10.2),          36, 25.0, 148.0, -1.45),
            ("03_after_dusk.png",     (-4.5, -58.0, 10.0),  (0.5, 0.0, 10.4),          36,  2.2, 152.0,  0.10),
            ("04_after_aerial_pv.png",(-26.0, -44.0, 34.0), (1.0, 1.5, 11.5),          32, 26.0, 142.0, -1.45),
            ("05_interior_l1.png",    (-1.2, -7.8, eye_l1), (3.8, -1.0, eye_l1 + 0.3), 20, 24.0, 148.0, -0.45),
            ("06_interior_l2_sky.png",(0.8, yc_s2, eye_l2), (-12.5, -2.5, eye_l2 - 0.1), 20, 24.0, 148.0, -0.45),
        ]
        rendered = [p_before] if p_before.is_file() else []
        for fname, pos, tgt, lens, elev, rot, exp in views:
            out_p = proof_dir / fname
            render_cam(scene, sky, bg, out_p, pos, tgt, lens, elev, rot, exp)
            rendered.append(out_p)

    labels = [
        "BEFORE (Legacy Tripo delivery-03)",
        "AFTER (AAA 7F Crown Landmark -Y Day)",
        "AFTER (Dusk Lantern + Teal Arches + Oculus LEDs)",
        "AFTER (Aerial 3/4: 3 Coupled PV Domes & Sky Oculus)",
        "AFTER Interior 1F Grand Lobby & Stair (Eye=1.68m)",
        "AFTER Interior 2F Walkable Skybridge -> Left Apt",
    ][:len(rendered)]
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
        "pw, ph, bh = spec['panel_w'], spec['panel_h'], 34\n"
        "sheet = Image.new('RGB', (pw * 3, (ph + bh) * 2), (18, 22, 26))\n"
        "draw = ImageDraw.Draw(sheet)\n"
        "try:\n"
        "    font = ImageFont.truetype('C:/Windows/Fonts/seguisb.ttf', 17)\n"
        "except Exception:\n"
        "    font = ImageFont.load_default()\n"
        "for idx, (p, title) in enumerate(zip(spec['panels'], spec['labels'])):\n"
        "    im = Image.open(p).convert('RGB').resize((pw, ph), Image.Resampling.LANCZOS)\n"
        "    x0, y0 = (idx % 3) * pw, (idx // 3) * (ph + bh)\n"
        "    fill = (116, 36, 36) if 'BEFORE' in title else (22, 76, 74)\n"
        "    draw.rectangle([x0, y0, x0 + pw, y0 + bh], fill=fill)\n"
        "    draw.text((x0 + 12, y0 + 7), title, fill=(244, 240, 228), font=font)\n"
        "    sheet.paste(im, (x0, y0 + bh))\n"
        "sheet.save(spec['out'], optimize=True)\n"
        "print('SAVED REVIEW SHEET:', spec['out'], sheet.size, flush=True)\n"
    )
    subprocess.run(["python", "-c", compose_code, str(spec_path)], check=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("arch_pos", nargs="?", type=Path)
    p.add_argument("--arch", type=Path)
    p.add_argument("--cook-dry-run", action="store_true")
    p.add_argument("--render-review", action="store_true")
    p.add_argument("--out-review", type=Path, default=None)
    p.add_argument("--samples", type=int, default=40)
    a = p.parse_args(argv)

    arch = (a.arch or a.arch_pos)
    if arch is None:
        raise ValueError("Provide architecture directory path via --arch")
    arch = arch.resolve()

    if a.render_review:
        out_p = (a.out_review or (arch / "review.png")).resolve()
        render_review_sheet(arch, out_p, samples=a.samples)
        return

    meta = check_contract(arch)
    check_blender_shell_glass_pv_and_scale(arch, meta)
    check_walk_and_doors(arch)
    if a.cook_dry_run:
        run_cook_dry_run(arch)
    print("RIBBON_CROWN FULL AUDIT: 100% PASS (0 ERRORS)!", flush=True)


if __name__ == "__main__":
    main()
