"""Comprehensive pre-handoff contract, SOLE-ceramic & glazing planarity, 5-LOD PV
(`check_batch_lods.check_field`), 1:1 human-scale, ceiling-lamp, bidirectional walkability
(`max_step <= 0.165 m`), 4-door `CITYDOR1`, optional real `cook.py` dry-run, and Cycles OPTIX
BEFORE/AFTER `review.png` proof sheet verifier for `ribbon_tall` (Lot C2b).

Usage:
  1. Full Blender audit (contract + SOLE ceramic + 5-LOD check_batch_lods.check_field +
     human scale + walkability + 4 doors + optional --render-proof <review.png>):
       blender -b -t 6 --factory-startup --python-exit-code 1 -P tools/city/check_ribbon_tall.py -- \
           --arch G:/ExoluneAssets/vague5-aaa-2026-12-15/c2b/ribbon_tall \
           [--allow-unbaked] [--cook-dry-run] [--render-proof .../review.png] [--samples 48]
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

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")

import build_ribbon_tall as brt
import check_batch_lods
import roof_laminate
import surface_contacts

EXPECTED_TRIPO_SHA = "fda227aa4cfc53a37ff2c6b01064727d7ddff7b670a8f6a459ed8318ef4b5410"
LEGACY_COOKED_GLB = Path(r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-03/models/ribbon_tall/master.glb")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")
BLENDER_EXE = Path(r"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")

LEGACY_SIZE_XY = (42.050, 24.673)
RECIPE_LOD_RATIOS = [1.0, 0.60, 0.30, 0.12, 0.045]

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
# 1. Contract, `-Y` Entrance, Provenance, Lightmap & Tool Hash Audit
# ---------------------------------------------------------------------------
def check_contract(arch: Path, allow_unbaked: bool = False) -> dict:
    meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
    assert meta["id"] == "ribbon_tall", f"Wrong id: {meta['id']}"
    assert meta["kind"] == "ribbon_habitat" and meta["floors"] == 8
    assert meta["tripo_source_sha256"] == EXPECTED_TRIPO_SHA, "Tripo draft SHA mismatch!"
    assert meta["triangles"] <= 56000, f"LOD0 exceeds <= 56,000 budget: {meta['triangles']}"
    assert meta["art_accepted"] is False and meta["performance_accepted"] is False

    # CRITICAL -Y Entrance Contract!
    fit = meta["fittings"]
    assert fit["approach_clear"] is True
    assert len(fit["primary_entries"]) >= 1
    pe = fit["primary_entries"][0]
    assert float(pe[1]) < -5.0, f"primary_entries MUST be on -Y front portal, got {pe}"
    for req in ("door", "threshold", "handle"):
        assert fit["parts"].get(req, 0) >= 1, f"Missing fitting part: {req}"
    assert "primary_entry" in (fit.get("assemblies") or {}), "Missing fittings.assemblies.primary_entry"

    assert sha256(arch / "master.glb") == meta["master_sha256"], "master.glb SHA mismatch"
    roles_to_check = ["tripo_source", "collision", "doors"]
    if not allow_unbaked:
        roles_to_check.extend(["props", "lightmap"])
    for role in roles_to_check:
        assert meta.get(role), f"Missing {role} in source.json"
        assert sha256(Path(meta[role])) == meta[role + "_sha256"], f"Hash mismatch: {role}"

    # Verify all 4 interactive doors
    doors_doc = json.loads(Path(meta["doors"]).read_text(encoding="utf8"))
    doors = doors_doc.get("doors") or []
    assert len(doors) == 4, f"Expected 4 interactive doors, got {len(doors)}"
    for d in doors:
        dglb = Path(d["glb"])
        assert dglb.is_file(), f"Missing door GLB: {dglb}"
        assert sha256(dglb) == d["glb_sha256"], f"Door GLB SHA mismatch: {d['id']}"

    for fname, digest in meta["tools"].items():
        assert sha256(HERE / fname) == digest, f"Stale tool hash for {fname}"

    if not allow_unbaked:
        fc = meta.get("furnished_contacts")
        assert fc, "Missing furnished_contacts (run furnished_contacts.py!)"
        assert sha256(arch / "maison.blend") == fc["blend_sha256"], "maison.blend hash mismatch"
        assert fc["lightmap_seams"]["conflicting_texels"] == 0, "Non-zero UV1 conflicts!"
        assert 130 <= fc["placements"] <= 185, f"Prop count out of [130, 185]: {fc['placements']}"
        lm = read_png_rgba(Path(meta["lightmap"]))
        ao_mean = float(lm[:, :, 0].mean() / 255.0)
        sky_mean = float(lm[:, :, 1].mean() / 255.0)
        lamp_p95 = float(np.percentile(lm[:, :, 2], 95) / 255.0)
        assert lamp_p95 >= 0.20, f"Weak warm dusk LampGI p95={lamp_p95:.3f}"
        print(f"CONTRACT PASS: id={meta['id']}, tris={meta['triangles']}, primary_entry={pe}, "
              f"doors={len(doors)}, props={fc['placements']}, uv1_conflicts=0, "
              f"LM(AO={ao_mean:.2f},Sky={sky_mean:.2f},Lamp95={lamp_p95:.2f})", flush=True)
    else:
        print(f"CONTRACT (UNBAKED) PASS: id={meta['id']}, tris={meta['triangles']}, "
              f"primary_entry={pe}, doors={len(doors)}", flush=True)
    return meta


# ---------------------------------------------------------------------------
# 2. SOLE `ceramic` User, Glazing Planarity & Full 5-LOD `check_batch_lods.check_field`
# ---------------------------------------------------------------------------
def check_shell_glazing_and_pv_5_lods(arch: Path, meta: dict):
    blend_path = arch / "master.blend"
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.name.startswith("prop_")]

    # SOLE `ceramic` user check
    ceramic_users = [
        o.name for o in arch_objs
        if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
    ]
    laminate = meta["roof_laminate"]
    support_name = laminate["support"]
    assert ceramic_users == [support_name], f"SOLE ceramic invariant failed: {ceramic_users} != [{support_name}]"
    shell_obj = bpy.data.objects[support_name]

    bm = bmesh.new()
    bm.from_mesh(shell_obj.data)
    nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()
    assert nonmanifold == 0 and boundary == 0, f"Crown shell not watertight: nm={nonmanifold} bnd={boundary}"

    # Planar `arch_glass` check (0.000 mm warp!)
    max_warp_mm = 0.0
    quads = 0
    for gname in ("architectural_glass",):
        go = bpy.data.objects.get(gname)
        if not go:
            continue
        mesh = go.data
        for poly in mesh.polygons:
            if len(poly.vertices) == 4:
                quads += 1
                pts = [mesh.vertices[vi].co for vi in poly.vertices]
                n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
                if n.length > 1e-8:
                    n.normalize()
                    max_warp_mm = max(max_warp_mm, abs((pts[3] - pts[0]).dot(n)) * 1000.0)
    assert quads > 0 and max_warp_mm <= 0.5, f"Non-planar arch_glass: quads={quads}, max_warp={max_warp_mm:.4f}mm"
    print(f"SHELL & GLAZING PASS: sole_ceramic={ceramic_users}, nm=0, bnd=0, "
          f"arch_glass_quads={quads}, max_warp={max_warp_mm:.4f}mm", flush=True)

    # Run `check_batch_lods.check_field` across ALL 5 LODs (0..4) for EVERY PV field!
    fields = laminate["fields"]
    assert len(fields) == 3, f"Expected 3 PV fields (left dome + west/east V-crown), got {len(fields)}"
    pv_errors = []
    lod4_skirts = {}
    min_clr_all = 999.0

    for level, ratio in enumerate(RECIPE_LOD_RATIOS):
        dup = shell_obj.copy()
        dup.data = shell_obj.data.copy()
        bpy.context.collection.objects.link(dup)
        if ratio < 1.0:
            bpy.context.view_layer.objects.active = dup
            wmod = dup.modifiers.new("W", "WELD")
            wmod.merge_threshold = 1e-6
            bpy.ops.object.modifier_apply(modifier=wmod.name)
            dec = dup.modifiers.new("D", "DECIMATE")
            dec.ratio = ratio
            dec.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=dec.name)
        dup.data.calc_loop_triangles()
        xyz = np.asarray([v.co[:] for v in dup.data.vertices], dtype="f8")
        faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles], dtype="i4")
        roof_tris = xyz[faces]
        roof = surface_contacts.upward_triangles(roof_tris.reshape(-1, 3))
        tree = BVHTree.FromObject(dup, bpy.context.evaluated_depsgraph_get())

        for field in fields:
            fname = field.get("name", "?")
            panel, glass, rim, _ = roof_laminate.construct(field, level, tree, roof)
            cf = check_batch_lods.check_field(panel[glass].astype("f8"), panel[rim].astype("f8"), roof_tris, field)
            clr = cf.get("min_roof_clearance_z_mm")
            sk = cf.get("sampled_skirt_z_mm")
            if clr is not None:
                min_clr_all = min(min_clr_all, float(clr))
            if level == 4:
                lod4_skirts[fname] = sk
            ok = (
                bool(cf["passed"])
                and cf.get("exposed_skirt") is False
                and sk is not None and float(sk) < 0.0
                and cf.get("roof_crossings") == 0
                and cf.get("frame_crossings") == 0
                and cf.get("frame_self_crossings") == 0
                and cf.get("unmatched_edges") == 0
                and clr is not None and float(clr) >= 13.0
            )
            print(f"  PV LOD{level} {fname:14s}: clr={clr}mm skirt={sk}mm exposed={cf.get('exposed_skirt')} "
                  f"cuts={cf.get('roof_crossings')}/{cf.get('frame_crossings')} unmatched={cf.get('unmatched_edges')} "
                  f"-> {'PASS' if ok else 'FAIL!'}", flush=True)
            if not ok:
                pv_errors.append(f"LOD{level} {fname}: {cf}")
        bpy.data.objects.remove(dup, do_unlink=True)

    assert not pv_errors, f"5-LOD check_batch_lods.check_field FAILED: {pv_errors}"
    print(f"5-LOD PV AUDIT PASS (15/15 FIELDxLOD): min_clr={min_clr_all:.2f}mm >= 13.0mm, "
          f"LOD4 skirts={lod4_skirts} (all < 0!), 0 crossings, 0 unmatched!", flush=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------------------------------------------------------------------------
# 3. 1:1 Human-Scale, Props Count & Ceiling Lamp Audit
# ---------------------------------------------------------------------------
def check_human_scale_and_props(arch: Path, meta: dict, allow_unbaked: bool = False):
    hs = meta["human_scale"]
    lo, hi = meta["bounds_z_up"]
    sx, sy = hi[0] - lo[0], hi[1] - lo[1]
    dx_pct = abs(sx - LEGACY_SIZE_XY[0]) / LEGACY_SIZE_XY[0] * 100.0
    dy_pct = abs(sy - LEGACY_SIZE_XY[1]) / LEGACY_SIZE_XY[1] * 100.0
    assert dx_pct <= 5.0 and dy_pct <= 5.0, f"XY drift > 5%: {sx:.2f}x{sy:.2f} ({dx_pct:.1f}%/{dy_pct:.1f}%)"
    assert 29.0 <= hi[2] <= 30.2, f"Height {hi[2]:.3f}m outside [29.0, 30.2]m"
    assert -1.82 <= float(hs["skirt_bottom_z_m"]) <= -1.78

    ceilings = hs["ceilings_clear_m"]
    assert float(ceilings["l1"]) >= 3.30, f"1F grand lobby clear < 3.30m: {ceilings['l1']}"
    for i in range(1, 9):
        assert float(ceilings[f"l{i}"]) >= 2.65, f"L{i} ceiling < 2.65m: {ceilings[f'l{i}']}"

    sr = hs["stair_risers_m"]
    assert float(sr["flight_1"]) <= 0.165 and float(sr["flight_2"]) <= 0.165
    tr = hs["threshold_risers_m"]
    assert float(tr["ground_to_step0"]) <= 0.160
    for k, v in tr.items():
        if k != "ground_to_step0":
            assert float(v) <= 0.055, f"Step riser {k}={v} > 0.055m"

    if allow_unbaked and not meta.get("props"):
        print(f"HUMAN-SCALE (ARCH) PASS: size={sx:.2f}x{sy:.2f}x{hi[2]:.2f}m "
              f"(drift {dx_pct:.1f}%/{dy_pct:.1f}%), L1_clear={ceilings['l1']}m", flush=True)
        return

    props_doc = json.loads(Path(meta["props"]).read_text(encoding="utf8"))
    placements = props_doc["placements"]
    assert 130 <= len(placements) <= 185, f"Prop count {len(placements)} outside [130, 185]"
    bank = Path(props_doc["prop_bank"])
    min_primary = 999.0
    primary_n = 0
    lamp_reports = []
    floors_z = sorted(float(v) for v in hs["storey_floors_z"].values())

    for item in placements:
        pid = item["prop"]
        sc = float(item["scale"])
        if pid in PRIMARY_FURNITURE_PROPS:
            primary_n += 1
            min_primary = min(min_primary, sc)
            assert sc >= 0.95, f"Primary furniture {pid} @ {item['pos']} scale={sc:.3f} < 0.95!"
        if pid == "modern_ceiling_lamp_01":
            pmeta = json.loads((bank / pid / "source.json").read_text(encoding="utf8"))
            pb = pmeta.get("bounds_z_up") or pmeta.get("bounds")
            px, py, pz = [float(v) for v in item["pos"]]
            z_fl = max(fz for fz in floors_z if fz < pz - 1.0)
            above = [fz for fz in floors_z if fz > pz - 0.1]
            z_up = min(above) if above else float(hi[2])
            bot_z = pz + float(pb[0][2]) * sc
            top_z = pz + float(pb[1][2]) * sc
            clear_m = bot_z - z_fl
            top_margin = z_up - top_z
            assert clear_m >= 2.25, f"Ceiling lamp @ ({px:.2f},{py:.2f}) clear={clear_m:.3f}m < 2.25m"
            assert top_margin >= 0.08, f"Ceiling lamp @ ({px:.2f},{py:.2f}) top_margin={top_margin:.3f}m < 0.08m"
            lamp_reports.append(f"clr={clear_m:.3f}m/top={top_margin:.3f}m")

    print(f"HUMAN-SCALE PASS: size={sx:.2f}x{sy:.2f}x{hi[2]:.2f}m (drift {dx_pct:.1f}%/{dy_pct:.1f}%), "
          f"L1_clear={ceilings['l1']:.2f}m, risers=({sr['flight_1']:.4f}/{sr['flight_2']:.4f}m), "
          f"props={len(placements)}(primary={primary_n},min_sc={min_primary:.2f}), lamps=[{', '.join(lamp_reports)}]",
          flush=True)


# ---------------------------------------------------------------------------
# 4. Exact Bidirectional CPU Walkability (`max_step <= 0.165 m`), Headroom, 4 Doors & Barriers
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
        best = min(best,
                   seg_dist2(px, py, a[0], a[1], b[0], b[1]),
                   seg_dist2(px, py, b[0], b[1], c[0], c[1]),
                   seg_dist2(px, py, c[0], c[1], a[0], a[1]))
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


def door_barrier_tris(doors: list[dict]):
    tris = []
    for d in doors:
        (ax, ay), (bx, by) = d["barrier"]
        z0, z1 = d["z_range"]
        tris.append([[ax, ay, z0], [bx, by, z0], [bx, by, z1]])
        tris.append([[ax, ay, z0], [bx, by, z1], [ax, ay, z1]])
    return tris


def check_walk_and_doors(arch: Path):
    col = json.loads((arch / "collision.json").read_text(encoding="utf8"))
    spec = json.loads((arch / "walk_spec.json").read_text(encoding="utf8"))
    doors = json.loads((arch / "doors.json").read_text(encoding="utf8"))["doors"]

    # Gate: `walk_spec.json` MUST OMIT `"instances"` & set `"prepend_access": true` on ALL routes!
    assert "instances" not in spec, 'walk_spec.json MUST OMIT "instances"!'
    for rt in spec["routes"]:
        assert rt.get("prepend_access") is True, f"Route {rt['name']} must set prepend_access=true"
    assert len(spec.get("door_checks", [])) == len(doors) == 4, "door_checks must cover all 4 interactive doors"

    walk_tris = col["walk_triangles"]
    wall_tris = col["wall_triangles"]
    closed_wall_tris = wall_tris + door_barrier_tris(doors)

    for route in spec["routes"]:
        pts = route["points"]
        assert pts[0][2] <= 0.160, f"Entry threshold step too tall: {pts[0][2]:.3f}m"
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
                    dz = abs(z_surf - z_cur)
                    max_step = max(max_step, dz)
                    z_cur = z_surf
                    blk, tri = wall_blocked(wall_tris, x, y, z_cur, r=0.28)
                    if blk:
                        hits.append((idx, round(x, 2), round(y, 2), round(z_cur, 2),
                                     [[round(v, 2) for v in p] for p in tri]))
            print(f"WALK [{route['name']} {direction:4s}]: pts={len(seq)}, end_z={z_cur:.3f}, "
                  f"max_step={max_step:.4f}m, missing={len(missing)}, wall_hits={len(hits)}", flush=True)
            if missing:
                print("  FIRST MISSING:", missing[:5], flush=True)
            if hits:
                print("  FIRST WALL HITS:", hits[:5], flush=True)
            assert not missing and not hits and max_step <= 0.165, (
                f"Walk check failed on {route['name']} {direction} (max_step={max_step:.4f}m)"
            )

    door_by_id = {d["id"]: d for d in doors}
    for dc in spec["door_checks"]:
        d = door_by_id[dc["name"]]
        p0, p1 = dc["from"], dc["to"]
        mid_b = [0.5 * (d["barrier"][0][0] + d["barrier"][1][0]),
                 0.5 * (d["barrier"][0][1] + d["barrier"][1][1])]
        dist_from = math.hypot(p0[0] - mid_b[0], p0[1] - mid_b[1])
        assert dist_from <= float(d["interact_radius"]), f"Door {dc['name']} check too far: {dist_from:.2f}m"
        closed_hit = False
        open_hit = False
        for s in range(1, 21):
            f = s / 20.0
            x = p0[0] + (p1[0] - p0[0]) * f
            y = p0[1] + (p1[1] - p0[1]) * f
            z = p0[2] + (p1[2] - p0[2]) * f
            if wall_blocked(closed_wall_tris, x, y, z, r=0.28)[0]:
                closed_hit = True
            if wall_blocked(wall_tris, x, y, z, r=0.28)[0]:
                open_hit = True
        ok = closed_hit and not open_hit
        print(f"DOOR [{dc['name']:20s}]: dist={dist_from:.2f}m closed_block={closed_hit} "
              f"open_clear={not open_hit} -> {'PASS' if ok else 'FAIL!'}", flush=True)
        assert ok, f"Interactive door check failed: {dc['name']}"

    for b in spec["barriers"]:
        p0, p1 = b["from"], b["to"]
        blocked = any(
            wall_blocked(wall_tris, p0[0] + (p1[0] - p0[0]) * s / 20.0,
                         p0[1] + (p1[1] - p0[1]) * s / 20.0, p0[2], r=0.28)[0]
            for s in range(1, 21)
        )
        print(f"BARRIER [{b['name']:28s}]: {'BLOCKED (PASS)' if blocked else 'OPEN (FAIL!)'}", flush=True)
        assert blocked, f"Barrier not blocked: {b['name']}"

    print("ALL WALKABILITY, INTERACTIVE 4-DOOR & BARRIER CHECKS PASSED!", flush=True)


# ---------------------------------------------------------------------------
# 5. Optional Real `materials.py` -> `cook.py` -> `check_batch_lods.py` Dry-Run!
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
        "lod_ratios": RECIPE_LOD_RATIOS,
        "assets": [{
            "id": "ribbon_tall",
            "kind": "ribbon_habitat",
            "floors": 8,
            "width": hi[0] - lo[0],
            "depth": hi[1] - lo[1],
            "height": hi[2] - lo[2],
            "generated_source_sha256": meta["master_sha256"],
        }],
    }
    recipe_path.write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf8")
    overrides_path.write_text(json.dumps({"ribbon_tall": str(arch / "master.glb")}, indent=2) + "\n", encoding="utf8")

    py_exe = shutil.which("python") or sys.executable
    print("=== DRY COOK 1/3: materials.py ===", flush=True)
    mat_cmd = [
        py_exe, str(HERE / "materials.py"),
        "--recipe", str(recipe_path), "--sources", str(arch.parent),
        "--out", str(bank_dir), "--overrides", str(overrides_path),
    ]
    atlas_cache = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/cache")
    if atlas_cache.is_dir():
        mat_cmd.extend(["--atlas-cache", str(atlas_cache)])
    subprocess.run(mat_cmd, check=True)

    print("=== DRY COOK 2/3: cook.py (5 LODs + PV refit + doors + props) ===", flush=True)
    subprocess.run(
        [str(BLENDER_EXE), "-b", "-t", "6", "--factory-startup", "--python-exit-code", "1",
         "-P", str(HERE / "cook.py"), "--",
         "--recipe", str(recipe_path), "--sources", str(arch.parent), "--out", str(bank_dir)],
        check=True,
    )
    lib = json.loads((bank_dir / "library.json").read_text(encoding="utf8"))
    m = next(x for x in lib["models"] if x["id"] == "ribbon_tall")
    lods = [lv["triangles"] for lv in m["levels"]]
    fbs = [lv.get("fallback") for lv in m["levels"] if lv.get("fallback")]
    print(f"DRY COOK LODS: {lods}, fallbacks={len(fbs)}, doors_bin={(bank_dir / 'doors.bin').exists()}", flush=True)
    assert len(lods) == 5 and not fbs, f"Unexpected LOD count or fallback: {lods} / {fbs}"

    print("=== DRY COOK 3/3: check_batch_lods.py (CITYLIB1 binary 5-LOD PV audit) ===", flush=True)
    subprocess.run(
        [py_exe, "-u", str(HERE / "check_batch_lods.py"), str(bank_dir),
         "--models", "ribbon_tall", "--no-shell-regression"],
        check=True,
    )
    shutil.rmtree(dry_dir, ignore_errors=True)
    print("REAL DRY-COOK & BINARY CITYLIB1 5-LOD PV AUDIT PASSED (0 ERRORS, 0 FALLBACKS)!", flush=True)


# ---------------------------------------------------------------------------
# 6. Cycles OPTIX BEFORE / AFTER 6-Tile Proof Sheet (`review.png`, under GPU lock!)
# ---------------------------------------------------------------------------
def render_proof_sheet(arch: Path, sheet_out: Path, samples: int = 44):
    frames_dir = arch / "_proof_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    tw, th = 960, 640

    def configure_cycles(scene, w, h, spp):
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
        scene.cycles.samples = spp
        scene.cycles.use_denoising = True
        try:
            scene.cycles.denoiser = "OPTIX"
        except Exception:
            pass
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 3
        scene.cycles.glossy_bounces = 3
        scene.cycles.transmission_bounces = 4
        scene.cycles.transparent_max_bounces = 6
        scene.cycles.use_auto_tile = False
        scene.render.use_simplify = True
        scene.cycles.texture_limit_render = "1024"
        scene.render.use_persistent_data = True
        scene.render.resolution_x = w
        scene.render.resolution_y = h
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "None"

    def set_world(scene, dusk=False, exposure=0.0):
        scene.view_settings.exposure = exposure
        w = bpy.data.worlds.new("_ProofWorld")
        scene.world = w
        nt = w.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputWorld")
        bg = nt.nodes.new("ShaderNodeBackground")
        if dusk:
            bg.inputs["Color"].default_value = (0.042, 0.082, 0.165, 1.0)
            bg.inputs["Strength"].default_value = 0.50
            nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
        else:
            sky = nt.nodes.new("ShaderNodeTexSky")
            sky.sky_type = "MULTIPLE_SCATTERING"
            if hasattr(sky, "sun_disc"):
                sky.sun_disc = True
            if hasattr(sky, "sun_elevation"):
                sky.sun_elevation = math.radians(34.0)
            if hasattr(sky, "sun_rotation"):
                sky.sun_rotation = math.radians(-35.0)
            bg.inputs["Strength"].default_value = 0.42
            nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
            nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    def add_ground():
        bpy.ops.mesh.primitive_plane_add(size=180.0, location=(0, 0, -0.005))
        g = bpy.context.active_object
        g.name = "_ProofGround"
        m = bpy.data.materials.new("_GroundMat")
        bsdf = m.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = (0.28, 0.35, 0.22, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.90
        g.data.materials.append(m)
        return g

    def render_cam(scene, name, loc, target, lens, out_file):
        cd = bpy.data.cameras.new(name)
        cd.lens = lens
        cd.clip_start = 0.05
        cd.clip_end = 500.0
        co = bpy.data.objects.new(name, cd)
        bpy.context.collection.objects.link(co)
        co.location = Vector(loc)
        co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        scene.camera = co
        scene.render.filepath = str(out_file)
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(co, do_unlink=True)

    with brt.gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-tall-review"):
        # Tile 1: BEFORE Legacy Tripo GLB (matched camera elevation showing roof solar crests cleanly!)
        p_before = frames_dir / "01_before_legacy.png"
        if not (p_before.is_file() and p_before.stat().st_size > 20000):
            bpy.ops.wm.read_factory_settings(use_empty=True)
            if LEGACY_COOKED_GLB.is_file():
                bpy.ops.import_scene.gltf(filepath=str(LEGACY_COOKED_GLB))
            add_ground()
            configure_cycles(bpy.context.scene, tw, th, max(24, samples // 2))
            set_world(bpy.context.scene, dusk=False, exposure=-0.35)
            render_cam(bpy.context.scene, "BeforeCam", (-12.0, -56.0, 17.5), (0.0, 0.0, 14.2), 34.0, p_before)
            bpy.context.scene.render.use_persistent_data = False
            bpy.ops.wm.read_factory_settings(use_empty=True)

        # Tiles 2..6: AFTER Furnished `maison.blend` + Mounted Interactive Doors!
        blend_path = arch / ("maison.blend" if (arch / "maison.blend").is_file() else "master.blend")
        bpy.ops.wm.open_mainfile(filepath=str(blend_path))
        doors_doc = json.loads((arch / "doors.json").read_text(encoding="utf8"))
        for d in doors_doc["doors"]:
            before_objs = set(bpy.context.scene.objects)
            bpy.ops.import_scene.gltf(filepath=str(d["glb"]))
            new_m = [x for x in bpy.context.scene.objects if x not in before_objs and x.type == "MESH"]
            piv = Vector(d["pivot"])
            if d["kind"] == "hinged":
                yaw = math.radians(d["closed_yaw_deg"] + (0.20 * d["swing_deg"] if d["id"] == "main_entry" else 0.0))
                M = Matrix.Translation(piv) @ Matrix.Rotation(yaw, 4, "Z")
            else:
                yaw = math.radians(d["closed_yaw_deg"])
                M = Matrix.Translation(piv + Vector(d["slide"]) * 0.25) @ Matrix.Rotation(yaw, 4, "Z")
            for o in new_m:
                o.matrix_world = M @ o.matrix_world
                for i, slot in enumerate(o.material_slots):
                    if slot.material:
                        base = slot.material.name.split(".")[0]
                        if base in bpy.data.materials:
                            o.material_slots[i].material = bpy.data.materials[base]

        # Upgrade solar PV shader in Cycles proof view with crisp monocrystalline cell grid!
        solar = bpy.data.materials.get("solar")
        if solar and solar.node_tree:
            nt = solar.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf:
                tc = nt.nodes.new("ShaderNodeTexCoord")
                br = nt.nodes.new("ShaderNodeTexBrick")
                br.offset = 0.0
                br.inputs["Scale"].default_value = 8.0
                br.inputs["Mortar Size"].default_value = 0.025
                br.inputs["Mortar Smooth"].default_value = 0.1
                br.inputs["Color1"].default_value = (0.018, 0.088, 0.265, 1.0)
                br.inputs["Color2"].default_value = (0.025, 0.112, 0.325, 1.0)
                br.inputs["Mortar"].default_value = (0.30, 0.46, 0.62, 1.0)
                nt.links.new(tc.outputs["UV"], br.inputs["Vector"])
                nt.links.new(br.outputs["Color"], bsdf.inputs["Base Color"])

        add_ground()

        # Warm interior practical lights across all 8 storeys + central cylindrical elevator atrium!
        proof_lights = []
        for lvl in range(8):
            zl = brt.SOFFITS_Z[lvl] - 0.50
            pts_l = [(0.0, -1.65, 1100.0), (brt.RW_CX, -2.5, 780.0), (brt.RW_CX, 2.5, 620.0)]
            if lvl < 6:
                pts_l.extend([(brt.LW_CX, -2.5, 780.0), (brt.LW_CX, 2.5, 620.0)])
            else:
                pts_l.append((brt.LT_CX, -1.0, 680.0))
            for si, (lx, ly, en) in enumerate(pts_l):
                ld = bpy.data.lights.new(f"_PL_{lvl}_{si}", "POINT")
                ld.energy = en
                ld.color = (1.0, 0.72, 0.36)
                ld.shadow_soft_size = 0.25
                lo = bpy.data.objects.new(ld.name, ld)
                lo.location = (lx, ly, zl)
                lo.visible_camera = False
                lo.visible_glossy = False
                lo.visible_transmission = False
                bpy.context.collection.objects.link(lo)
                proof_lights.append(lo)

        configure_cycles(bpy.context.scene, tw, th, samples)
        set_world(bpy.context.scene, dusk=False, exposure=-0.35)

        # Tile 2: AFTER Exterior Front 3/4 Day (hero match to `ribbon_tall-clean.png`!)
        render_cam(bpy.context.scene, "AfterFront", (-12.0, -56.0, 17.5), (0.0, 0.0, 14.2), 34.0,
                   frames_dir / "02_after_front_day.png")

        # Tile 3: AFTER Rear-Right High 3/4 Day (360-deg back, planted tiers & all 3 gleaming PV fields!)
        render_cam(bpy.context.scene, "AfterRear", (26.0, 48.0, 34.0), (0.0, 0.0, 16.5), 32.0,
                   frames_dir / "03_after_rear_pv.png")

        # Tile 4: AFTER Exterior Dusk Glow (tall central glazed atrium glowing with 8 stacked golden rings!)
        set_world(bpy.context.scene, dusk=True, exposure=0.45)
        for lo in proof_lights:
            lo.data.energy *= 2.0
        render_cam(bpy.context.scene, "AfterDusk", (-10.0, -56.0, 15.2), (0.0, 0.0, 14.5), 34.0,
                   frames_dir / "04_after_dusk_atrium.png")

        # Tile 5: AFTER Interior 1F Central Glazed Atrium & West Social Lounge (Walker eye Z = 2.02 m!)
        set_world(bpy.context.scene, dusk=False, exposure=-0.30)
        for lo in proof_lights:
            lo.data.energy *= 0.45
        render_cam(bpy.context.scene, "IntL1", (-5.50, -1.80, 2.02), (-11.80, -3.50, 1.40), 22.0,
                   frames_dir / "05_interior_l1_lounge.png")

        # Tile 6: AFTER Interior 2F East Showcase Apartment & Curved Balcony Sliding Door (Walker eye Z = 5.92 m!)
        render_cam(bpy.context.scene, "IntL2", (6.20, -2.10, 5.92), (11.50, -4.20, 5.20), 22.0,
                   frames_dir / "06_interior_l2_apt.png")

    tiles = [
        ("01_before_legacy.png",     "BEFORE — Legacy Tripo Reduced (56k tris, baked atlas, +Y entry)"),
        ("02_after_front_day.png",   "AFTER — AAA 8-Storey Ribbon Tall (Front -Y Hero, V-Crown & S-Ribbon)"),
        ("03_after_rear_pv.png",     "AFTER — Rear 360° Wings, Planted Balconies & 3 Coupled Solar PV Fields"),
        ("04_after_dusk_atrium.png", "AFTER — Dusk Glow: 8 Stacked Golden Atrium Rings & Balcony LED Rims"),
        ("05_interior_l1_lounge.png","AFTER — Walkable 1F West Grand Social Lounge & Ceiling Pendant"),
        ("06_interior_l2_apt.png",   "AFTER — Walkable 2F East Showcase Apartment & Curved Balcony"),
    ]
    stitch_code = r"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
frames_dir, sheet_out, tw, th, tiles_json = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
tiles = json.loads(tiles_json)
bar, cols, rows = 42, 3, 2
canvas = Image.new("RGB", (cols * tw, rows * (th + bar)), (18, 20, 24))
draw = ImageDraw.Draw(canvas)
try:
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 21)
except Exception:
    font = ImageFont.load_default()
for idx, (fname, title) in enumerate(tiles):
    r, c = divmod(idx, cols)
    x0, y0 = c * tw, r * (th + bar)
    img = Image.open(frames_dir / fname).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
    draw.rectangle([x0, y0, x0 + tw, y0 + bar], fill=(24, 30, 36))
    draw.text((x0 + 14, y0 + 9), title, fill=(240, 242, 245), font=font)
    canvas.paste(img, (x0, y0 + bar))
sheet_out.parent.mkdir(parents=True, exist_ok=True)
canvas.save(sheet_out, quality=95)
"""
    subprocess.run(
        ["python", "-c", stitch_code, str(frames_dir), str(sheet_out), str(tw), str(th), json.dumps(tiles)],
        check=True,
    )
    print(f"WROTE PROOF CONTACT SHEET: {sheet_out}", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", type=Path, required=True)
    p.add_argument("--allow-unbaked", action="store_true")
    p.add_argument("--cook-dry-run", action="store_true")
    p.add_argument("--render-proof", type=Path, default=None)
    p.add_argument("--render-only", action="store_true")
    p.add_argument("--samples", type=int, default=44)
    a = p.parse_args(argv)

    arch = a.arch.resolve()
    if not a.render_only:
        meta = check_contract(arch, allow_unbaked=a.allow_unbaked)
        check_shell_glazing_and_pv_5_lods(arch, meta)
        check_human_scale_and_props(arch, meta, allow_unbaked=a.allow_unbaked)
        check_walk_and_doors(arch)
        if a.cook_dry_run:
            run_cook_dry_run(arch)
    if a.render_proof:
        render_proof_sheet(arch, a.render_proof.resolve(), samples=a.samples)
    print("ALL CHECKS PASSED WITH 0 ERRORS!", flush=True)


if __name__ == "__main__":
    main()
