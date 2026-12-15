"""Comprehensive pre-handoff contract, SOLE-ceramic 5-LOD PV (`check_batch_lods.check_field`),
planar glazing, 1:1 human-scale, ceiling lamp clearance, interactive door (`CITYDOR1`) & CPU
walkability verifier, and Cycles OPTIX contact-sheet proof renderer for `ribbon_helix` (Lot C2b).

Usage:
  python tools/city/check_ribbon_helix.py <arch_dir> [--allow-unbaked] [--render-proof <review.png>] [--samples 48]
"""
import argparse
import contextlib
import ctypes
import hashlib
import json
import math
import os
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
EXPECTED_TRIPO_SHA = "e8279b20f9df2b6f635ccec917b89d7c296daebd74a2cfac4ce922c76dcdb624"
LEGACY_COOKED_GLB = Path(r"E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/ribbon_helix/master.glb")
GPU_LOCK_PATH = Path(r"G:/ExoluneAssets/vague5-aaa-2026-12-15/gpu.lock")
BLENDER_EXE = Path(r"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")

TARGET_SIZE_XY = (22.220, 20.742)
TARGET_HEIGHT_Z = 27.201

ALLOWED_SCANS = {
    "",
    "white_plaster_02",
    "fine_grained_wood",
    "oak_veneer_01",
    "plank_flooring_04",
    "metal_plate_02",
    "rustic_stone_wall_02",
    "sandstone_blocks_08",
    "smooth_concrete_floor",
    "stone_tile_wall",
    "rough_linen",
}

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


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        handle = ctypes.windll.kernel32.OpenProcess(0x1000 | 0x00100000, False, int(pid))
        if not handle:
            return False
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == 0x00000102
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


@contextlib.contextmanager
def gpu_lock(lock_path: Path = GPU_LOCK_PATH, owner: str = "c2b-ribbon-helix-check", poll_s: float = 3.0):
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    acquired = False
    while not acquired:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f"{os.getpid()} {time.time():.1f} {owner}\n".encode("utf8"))
            finally:
                os.close(fd)
            acquired = True
            print(f"[gpu_lock] Acquired {lock_path} (pid={os.getpid()}, owner={owner})", flush=True)
        except FileExistsError:
            try:
                parts = lock_path.read_text(encoding="utf8", errors="replace").strip().split()
                pid = int(parts[0]) if parts and parts[0].isdigit() else -1
                if pid > 0 and not _pid_alive(pid):
                    lock_path.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            time.sleep(poll_s)
    try:
        yield
    finally:
        try:
            lock_path.unlink(missing_ok=True)
            print(f"[gpu_lock] Released {lock_path}", flush=True)
        except OSError:
            pass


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
# 1. Contract, Scans & Provenance Check
# ---------------------------------------------------------------------------
def check_contract(arch: Path, allow_unbaked: bool = False):
    meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
    assert meta["id"] == "ribbon_helix", f"Wrong id: {meta['id']}"
    assert meta["kind"] == "ribbon_habitat" and meta["floors"] == 9
    assert meta["tripo_source_sha256"] == EXPECTED_TRIPO_SHA, "Draft SHA mismatch"
    assert meta["triangles"] <= 56000, f"Too many tris: {meta['triangles']} > 56000"
    assert meta["art_accepted"] is False and meta["performance_accepted"] is False

    # Approved 2K scans only!
    for mname, prof in (meta.get("material_profiles") or {}).items():
        sc = prof.get("scan", "")
        assert sc in ALLOWED_SCANS, f"Disallowed scan {sc!r} on material {mname!r}"

    # `-Y` front entrance & fittings contract
    fit = meta["fittings"]
    assert fit["approach_clear"] is True
    assert len(fit["primary_entries"]) >= 1
    pe = fit["primary_entries"][0]
    assert abs(pe[0]) < 0.5 and pe[1] < -5.0, f"Primary entry not on -Y front: {pe}"
    for req in ("door", "threshold", "handle"):
        assert fit["parts"].get(req, 0) >= 1, f"Missing fitting {req}"
    assert "primary_entry" in (fit.get("assemblies") or {}), "Missing assemblies.primary_entry"

    assert sha256(arch / "master.glb") == meta["master_sha256"]
    roles_to_check = ["tripo_source", "collision", "doors"]
    if not allow_unbaked:
        roles_to_check.extend(["props", "lightmap"])
    for role in roles_to_check:
        assert meta.get(role), f"Missing {role} in source.json"
        assert sha256(Path(meta[role])) == meta[role + "_sha256"], f"Hash mismatch: {role}"

    # Interactive doors manifest + GLBs integrity (strictly 4 doors)
    doors_doc = json.loads(Path(meta["doors"]).read_text(encoding="utf8"))
    doors = doors_doc.get("doors") or []
    assert len(doors) == 4, f"Expected 4 interactive doors, got {len(doors)}"
    for d in doors:
        dglb = Path(d["glb"])
        assert dglb.is_file(), f"Missing door GLB: {dglb}"
        assert sha256(dglb) == d["glb_sha256"], f"Door GLB SHA mismatch: {d['id']}"
        dh = float(d["z_range"][1]) - float(d["z_range"][0])
        assert 2.15 <= dh <= 2.40, f"Door {d['id']} height {dh:.3f} m outside [2.15, 2.40] m"

    for fname, digest in meta["tools"].items():
        assert sha256(HERE / fname) == digest, f"Stale tool hash for {fname}"

    # walk_spec.json MUST omit `"instances"` and set `"prepend_access": true`
    spec = json.loads((arch / "walk_spec.json").read_text(encoding="utf8"))
    assert "instances" not in spec, "walk_spec.json MUST omit hardcoded 'instances'!"
    assert all(rt.get("prepend_access") is True for rt in spec.get("routes", [])), (
        "All walk_spec routes must set prepend_access=true"
    )
    assert len(spec.get("door_checks", [])) == 4, "walk_spec.json must have door_checks for all 4 doors"

    if not allow_unbaked:
        fc = meta.get("furnished_contacts")
        assert fc, "Missing furnished_contacts"
        assert sha256(arch / "maison.blend") == fc["blend_sha256"], "maison.blend hash mismatch"
        assert fc["lightmap_seams"]["conflicting_texels"] == 0, "Non-zero UV1 conflicts"
        assert 120 <= fc["placements"] <= 185, f"Prop count out of [120, 185]: {fc['placements']}"
        lm = read_png_rgba(Path(meta["lightmap"]))
        ao_mean = float(lm[:, :, 0].mean() / 255.0)
        sky_mean = float(lm[:, :, 1].mean() / 255.0)
        lamp_p95 = float(np.percentile(lm[:, :, 2], 95) / 255.0)
        assert lamp_p95 >= 0.20, f"Weak warm dusk LampGI p95={lamp_p95:.3f}"
        print(
            f"CONTRACT PASS: id={meta['id']}, floors={meta['floors']}, tris={meta['triangles']}, "
            f"doors={len(doors)}, props={fc['placements']}, uv1_conflicts=0, "
            f"LM(AO={ao_mean:.2f},Sky={sky_mean:.2f},Lamp95={lamp_p95:.2f}), "
            f"{len(meta['tools'])} tool hashes verified!",
            flush=True,
        )
    else:
        print(
            f"CONTRACT (UNBAKED) PASS: id={meta['id']}, floors={meta['floors']}, "
            f"tris={meta['triangles']}, doors={len(doors)}",
            flush=True,
        )
    return meta


# ---------------------------------------------------------------------------
# 2. Blender-Backed Geometry Audit: SOLE ceramic + Glazing Planarity + 5-LOD `check_batch_lods.check_field`
# ---------------------------------------------------------------------------
BLENDER_MESH_PV_AUDIT = r'''
import json, sys
from pathlib import Path
import bmesh, bpy, numpy as np
from mathutils import Vector

HERE = Path(sys.argv[sys.argv.index('--') + 1])
arch = Path(sys.argv[sys.argv.index('--') + 2])
out_json = Path(sys.argv[sys.argv.index('--') + 3])

sys.path.insert(0, str(HERE))
if Path("E:/ExoluneTools/city-python").is_dir():
    sys.path.append("E:/ExoluneTools/city-python")
import check_batch_lods
import roof_laminate
import surface_contacts

bpy.ops.wm.open_mainfile(filepath=str(arch / "master.blend"))
meta = json.loads((arch / "source.json").read_text(encoding="utf8"))
spec = meta["roof_laminate"]
support_name = spec["support"]
shell_obj = bpy.data.objects.get(support_name)
assert shell_obj is not None, f"Missing support object {support_name}"

# 1. SOLE ceramic material user + manifold dome check
arch_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
ceramic_users = [
    o.name for o in arch_objs
    if any(m and m.get("city_material") == "ceramic" for m in o.data.materials)
]
bm = bmesh.new()
bm.from_mesh(shell_obj.data)
nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
boundary = sum(1 for e in bm.edges if e.is_boundary)
bm.free()
assert ceramic_users == [support_name], f"SOLE ceramic violated: {ceramic_users}"
assert nonmanifold == 0 and boundary == 0, f"Dome shell not closed manifold: nm={nonmanifold}, bd={boundary}"

# 2. Planar glazing check (`arch_glass`, warp <= 1.0 mm)
max_warp_mm = 0.0
glass_quads = 0
for o in arch_objs:
    if any(m and m.get("city_material") == "arch_glass" for m in o.data.materials):
        mesh = o.data
        for poly in mesh.polygons:
            if len(poly.vertices) == 4:
                glass_quads += 1
                pts = [mesh.vertices[vi].co for vi in poly.vertices]
                n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
                if n.length > 1e-8:
                    n.normalize()
                    max_warp_mm = max(max_warp_mm, abs((pts[3] - pts[0]).dot(n)) * 1000.0)
assert glass_quads > 0 and max_warp_mm <= 1.0, f"Glass planarity failed: quads={glass_quads}, warp={max_warp_mm:.4f}mm"

# 3. Full 5-LOD `check_batch_lods.check_field` across LOD0..LOD4 (exact production cook.py decimation!)
ratios = [1.0, 0.60, 0.30, 0.12, 0.045]
pv_lods = []
for level, ratio in enumerate(ratios):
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
    xyz = np.asarray([v.co[:] for v in dup.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in dup.data.loop_triangles])
    raw = xyz[faces].reshape(-1, 3)
    roof_tris = xyz[faces].astype("f8")
    tree = roof_laminate.roof_surface(raw)
    roof_up = surface_contacts.upward_triangles(raw)
    for fi, field in enumerate(spec["fields"]):
        panel, glass, rim, rep = roof_laminate.construct(field, level, tree, roof_up)
        cf = check_batch_lods.check_field(
            panel[glass].astype("f8"), panel[rim].astype("f8"), roof_tris, field
        )
        cf["lod"] = level
        cf["field"] = field.get("name", f"field_{fi}")
        pv_lods.append(cf)
        assert cf["passed"] is True, f"LOD{level} check_field FAILED: {cf}"
        assert cf["exposed_skirt"] is False, f"LOD{level} exposed_skirt=True: {cf}"
        assert cf["sampled_skirt_z_mm"] is not None and cf["sampled_skirt_z_mm"] < 0.0, (
            f"LOD{level} skirt not negative: {cf['sampled_skirt_z_mm']} mm"
        )
        assert cf["unmatched_edges"] == 0, f"LOD{level} unmatched_edges={cf['unmatched_edges']}"
        assert cf["frame_crossings"] == 0 and cf["roof_crossings"] == 0 and cf["frame_self_crossings"] == 0, (
            f"LOD{level} crossings non-zero: {cf}"
        )
        assert cf["min_roof_clearance_z_mm"] is not None and cf["min_roof_clearance_z_mm"] >= 13.0, (
            f"LOD{level} min_roof_clearance_z_mm={cf['min_roof_clearance_z_mm']} < 13.0 mm"
        )
    bpy.data.objects.remove(dup, do_unlink=True)

# 4. Also export LOD0 world triangles for exact vertical ceiling-lamp cavity verification!
all_tris = []
for o in arch_objs:
    o.data.calc_loop_triangles()
    M = o.matrix_world
    vs = [M @ v.co for v in o.data.vertices]
    for t in o.data.loop_triangles:
        all_tris.append([[vs[i].x, vs[i].y, vs[i].z] for i in t.vertices])
np.save(str(arch / "_audit_lod0_tris.npy"), np.asarray(all_tris, dtype="f4"))

report = dict(
    ceramic_users=ceramic_users,
    dome_nonmanifold=nonmanifold,
    dome_boundary=boundary,
    glass_quads=glass_quads,
    glass_max_warp_mm=round(max_warp_mm, 4),
    pv_lods=[
        dict(
            lod=r["lod"],
            field=r["field"],
            passed=r["passed"],
            min_roof_clearance_z_mm=r["min_roof_clearance_z_mm"],
            sampled_skirt_z_mm=r["sampled_skirt_z_mm"],
            exposed_skirt=r["exposed_skirt"],
            unmatched_edges=r["unmatched_edges"],
            frame_crossings=r["frame_crossings"],
            roof_crossings=r["roof_crossings"],
            frame_self_crossings=r["frame_self_crossings"],
        )
        for r in pv_lods
    ],
)
out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
print("BLENDER_PV_GLASS_AUDIT_PASS", flush=True)
'''


def check_mesh_and_pv_5lods(arch: Path):
    audit_dir = arch / "_audit_tmp"
    audit_dir.mkdir(parents=True, exist_ok=True)
    helper = audit_dir / "_audit_mesh_pv.py"
    out_json = audit_dir / "mesh_pv_report.json"
    helper.write_text(BLENDER_MESH_PV_AUDIT, encoding="utf8")
    proc = subprocess.run(
        [
            str(BLENDER_EXE), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(helper), "--", str(HERE), str(arch), str(out_json),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr, file=sys.stderr)
        raise RuntimeError("Blender SOLE-ceramic / glazing / 5-LOD PV check_field audit FAILED")
    rep = json.loads(out_json.read_text(encoding="utf8"))
    print(
        f"MESH & GLAZING PASS: sole_ceramic={rep['ceramic_users']}, "
        f"glass_quads={rep['glass_quads']}, max_warp={rep['glass_max_warp_mm']}mm (<= 1.0mm)",
        flush=True,
    )
    for row in rep["pv_lods"]:
        print(
            f"  PV LOD{row['lod']} [{row['field']}]: passed={row['passed']}, "
            f"clr={row['min_roof_clearance_z_mm']}mm, skirt={row['sampled_skirt_z_mm']}mm, "
            f"exposed={row['exposed_skirt']}, unmatched={row['unmatched_edges']}, "
            f"cuts=({row['frame_crossings']},{row['roof_crossings']},{row['frame_self_crossings']})",
            flush=True,
        )
    return rep


# ---------------------------------------------------------------------------
# 3. 1:1 Human-Scale & Exact Vertical Ray-Cast Ceiling Lamp Audit
# ---------------------------------------------------------------------------
def _vertical_ray_hits(tris: np.ndarray, rx: float, ry: float) -> list[tuple[float, float]]:
    if not len(tris):
        return []
    xmin = tris[:, :, 0].min(axis=1)
    xmax = tris[:, :, 0].max(axis=1)
    ymin = tris[:, :, 1].min(axis=1)
    ymax = tris[:, :, 1].max(axis=1)
    cand = tris[(xmin <= rx) & (rx <= xmax) & (ymin <= ry) & (ry <= ymax)]
    hits = []
    for t in cand:
        ax, ay, az = t[0]
        bx, by, bz = t[1]
        cx, cy, cz = t[2]
        v0x, v0y = bx - ax, by - ay
        v1x, v1y = cx - ax, cy - ay
        det = v0x * v1y - v1x * v0y
        if abs(det) < 1e-8:
            continue
        dx, dy = rx - ax, ry - ay
        u = (dx * v1y - v1x * dy) / det
        v = (v0x * dy - dx * v0y) / det
        w = 1.0 - u - v
        if u >= -1e-5 and v >= -1e-5 and w >= -1e-5:
            z = w * az + u * bz + v * cz
            n = np.cross(t[1] - t[0], t[2] - t[0])
            nl = float(np.linalg.norm(n))
            nz = float(n[2] / nl) if nl > 1e-12 else 0.0
            hits.append((float(z), nz))
    return sorted(hits, key=lambda h: h[0])


def _point_in_prop_xy(px: float, py: float, placement: dict, bounds_z_up, margin: float = 0.08) -> bool:
    tx, ty = placement["pos"][:2]
    sc = float(placement.get("scale", 1.0))
    rad = math.radians(-float(placement.get("yaw_deg", 0.0)))
    c, s = math.cos(rad), math.sin(rad)
    dx, dy = px - tx, py - ty
    lx = dx * c - dy * s
    ly = dx * s + dy * c
    lo, hi = bounds_z_up
    return (lo[0] * sc - margin <= lx <= hi[0] * sc + margin) and (lo[1] * sc - margin <= ly <= hi[1] * sc + margin)


def check_human_scale(arch: Path, meta: dict, allow_unbaked: bool = False):
    hs = meta.get("human_scale")
    assert hs, "Missing human_scale block in source.json"

    lo, hi = meta["bounds_z_up"]
    sx, sy = hi[0] - lo[0], hi[1] - lo[1]
    dx_pct = abs(sx - TARGET_SIZE_XY[0]) / TARGET_SIZE_XY[0] * 100.0
    dy_pct = abs(sy - TARGET_SIZE_XY[1]) / TARGET_SIZE_XY[1] * 100.0
    assert dx_pct <= 3.0 and dy_pct <= 3.0, f"XY drift exceeds ±3%: {sx:.2f}x{sy:.2f} ({dx_pct:.2f}%, {dy_pct:.2f}%)"
    assert 26.8 <= hi[2] <= 27.5, f"Total height {hi[2]:.3f} m outside [26.8, 27.5] m"
    assert -1.82 <= lo[2] <= -1.78, f"Plinth skirt Z min {lo[2]:.3f} m not -1.80 m"

    ceilings = hs["ceilings_clear_m"]
    assert float(ceilings["l1"]) >= 3.30, f"1F lobby clear height < 3.30 m: {ceilings['l1']}"
    for i in range(1, 10):
        val = float(ceilings[f"l{i}"])
        assert val >= 2.65, f"Ceiling clearance below 2.65 m on L{i}: {val:.3f} m"

    sr = hs["stair_risers_m"]
    assert float(sr["flight_1f_2f"]) <= 0.165, f"Flight 1 riser > 0.165 m: {sr['flight_1f_2f']}"
    assert float(sr["flight_2f_3f"]) <= 0.165, f"Flight 2 riser > 0.165 m: {sr['flight_2f_3f']}"

    tr = hs["threshold_risers_m"]
    for step_name, r in tr.items():
        assert float(r) <= 0.160, f"Threshold riser too tall ({step_name}): {r:.4f} m"
    assert float(tr["step0_to_step1"]) <= 0.055, f"Step 0->1 violates 0.055m rule: {tr['step0_to_step1']}"

    assert 0.98 <= float(hs["stair_guard_height_m"]) <= 1.12
    assert 0.98 <= float(hs["balcony_guard_height_m"]) <= 1.12
    assert 0.95 <= float(hs["door_handle_center_above_floor_m"]) <= 1.15
    assert -1.82 <= float(hs["skirt_bottom_z_m"]) <= -1.78

    if allow_unbaked and not meta.get("props"):
        print(
            f"HUMAN-SCALE (ARCH) PASS: size={sx:.2f}x{sy:.2f}x{hi[2]:.2f}m (drift {dx_pct:.2f}%/{dy_pct:.2f}%), "
            f"l1_ceil={ceilings['l1']:.2f}m, min_ceil={min(ceilings.values()):.2f}m, "
            f"stairs={sr['flight_1f_2f']:.4f}/{sr['flight_2f_3f']:.4f}m",
            flush=True,
        )
        return

    props_doc = json.loads(Path(meta["props"]).read_text(encoding="utf8"))
    placements = props_doc["placements"]
    bank = Path(props_doc["prop_bank"])
    assert 120 <= len(placements) <= 185, f"Prop count {len(placements)} outside [120, 185]"

    bounds_cache = {}

    def get_bounds(pid: str):
        if pid not in bounds_cache:
            pmeta = json.loads((bank / pid / "source.json").read_text(encoding="utf8"))
            bounds_cache[pid] = pmeta.get("bounds_z_up") or pmeta.get("bounds")
        return bounds_cache[pid]

    min_primary_scale = 999.0
    primary_count = 0
    for item in placements:
        pid = item["prop"]
        sc = float(item["scale"])
        if pid in PRIMARY_FURNITURE_PROPS:
            primary_count += 1
            min_primary_scale = min(min_primary_scale, sc)
            assert sc >= 0.95 - 1e-6, f"Primary furniture {pid} @ {item['pos']} scale={sc:.4f} < 0.95"

    # Exact `check_batch_walk.py` ceiling lamp clearance & upper cavity audit!
    lod0_npy = arch / "_audit_lod0_tris.npy"
    mtris = np.load(str(lod0_npy)).astype("f8") if lod0_npy.is_file() else np.zeros((0, 3, 3), dtype="f8")
    col = json.loads((arch / "collision.json").read_text(encoding="utf8"))
    wtris = np.asarray(col["walk_triangles"], dtype="f8")
    table_placements = [pl for pl in placements if pl["prop"] in TABLE_PROPS]
    lamp_bounds = get_bounds("modern_ceiling_lamp_01")
    lamp_lo_z, lamp_hi_z = float(lamp_bounds[0][2]), float(lamp_bounds[1][2])

    pendant_summary = []
    for pl in (p for p in placements if p["prop"] == "modern_ceiling_lamp_01"):
        x, y, z_top = [float(v) for v in pl["pos"]]
        sc = float(pl["scale"])
        z_bot = z_top + lamp_lo_z * sc
        z_cap = z_top + lamp_hi_z * sc
        whits = [z for z, _ in _vertical_ray_hits(wtris, x, y) if z < z_cap - 1.0]
        mhits = _vertical_ray_hits(mtris, x, y)
        mesh_floors = [z for z, nz in mhits if nz > 0.5 and z < z_cap - 1.0]
        floor_z = max(whits + mesh_floors) if (whits or mesh_floors) else 0.0
        clear_m = z_bot - floor_z
        over_table = any(
            abs(float(tp["pos"][2]) - floor_z) <= 0.30 and _point_in_prop_xy(x, y, tp, get_bounds(tp["prop"]))
            for tp in table_placements
        )
        req_clear = 2.05 if over_table else 2.25
        above_head = [z for z, _ in mhits if z > floor_z + 1.80]
        ceil_z = min(above_head) if above_head else None

        roof_samples, upper_floor_samples = [], []
        for ox, oy in ((0.0, 0.0), (0.08, 0.0), (-0.08, 0.0), (0.0, 0.08), (0.0, -0.08)):
            px, py = x + ox, y + oy
            phits = _vertical_ray_hits(mtris, px, py)
            ref_c = ceil_z if ceil_z is not None else (z_cap - 0.10)
            up_skins = sorted([z for z, nz in phits if z > ref_c + 0.05 and nz > 0.2], reverse=True)
            if up_skins:
                rz = up_skins[1] if len(up_skins) >= 2 and (up_skins[0] - up_skins[1]) < 0.09 else up_skins[0]
                roof_samples.append(rz)
            wf_above = [z for z, _ in _vertical_ray_hits(wtris, px, py) if z > ref_c + 0.05]
            if wf_above:
                upper_floor_samples.append(min(wf_above))
        limits = [v for v in (min(roof_samples) if roof_samples else None,
                              min(upper_floor_samples) if upper_floor_samples else None) if v is not None]
        top_margin_m = (min(limits) - z_cap) if limits else None
        assert clear_m >= req_clear - 1e-4, f"Lamp @ ({x:.2f},{y:.2f},{z_top:.2f}) clear={clear_m:.3f}m < {req_clear}m"
        assert top_margin_m is not None and top_margin_m >= 0.08 - 1e-4, (
            f"Lamp @ ({x:.2f},{y:.2f},{z_top:.2f}) top_margin={top_margin_m} < 0.08m"
        )
        pendant_summary.append(f"clr={clear_m:.2f}m/margin={top_margin_m:.2f}m({'tbl' if over_table else 'circ'})")

    print(
        f"HUMAN-SCALE PASS: size={sx:.2f}x{sy:.2f}x{hi[2]:.2f}m (drift {dx_pct:.2f}%/{dy_pct:.2f}%), "
        f"l1_ceil={ceilings['l1']:.2f}m, min_ceil={min(ceilings.values()):.2f}m, "
        f"stairs={sr['flight_1f_2f']:.4f}/{sr['flight_2f_3f']:.4f}m, "
        f"primary_furniture={primary_count}(min_sc={min_primary_scale:.2f}), "
        f"pendants=[{', '.join(pendant_summary)}]",
        flush=True,
    )


# ---------------------------------------------------------------------------
# 4. Exact CPU Walkability, Interactive Door & Barrier Verification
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
        tmin = min(t[0][2], t[1][2], t[2][2])
        tmax = max(t[0][2], t[1][2], t[2][2])
        if tmax < z0 or tmin > z1:
            continue
        if (px + r < min(t[0][0], t[1][0], t[2][0]) or px - r > max(t[0][0], t[1][0], t[2][0]) or
                py + r < min(t[0][1], t[1][1], t[2][1]) or py - r > max(t[0][1], t[1][1], t[2][1])):
            continue
        poly = clip_poly_z(list(t), z0, True)
        poly = clip_poly_z(poly, z1, False)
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
    walk_tris = col["walk_triangles"]
    wall_tris = col["wall_triangles"]
    closed_wall_tris = wall_tris + door_barrier_tris(doors)

    for route in spec["routes"]:
        pts = route["points"]
        assert pts[0][2] <= 0.160, f"Entry threshold step too tall: {pts[0][2]:.3f}m > 0.160m"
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
                    dz = abs(z_surf - z_cur)
                    max_step = max(max_step, dz)
                    z_cur = z_surf
                    blk, tri = wall_blocked(wall_tris, x, y, z_cur, r=0.28)
                    if blk:
                        hits.append((idx, round(x, 2), round(y, 2), round(z_cur, 2),
                                     [[round(v, 2) for v in p] for p in tri]))
            print(
                f"WALK [{route['name']} {direction:4s}]: pts={len(seq)}, end_z={z_cur:.3f}, "
                f"max_step={max_step:.3f}m, missing={len(missing)}, wall_hits={len(hits)}",
                flush=True,
            )
            if missing:
                print("  FIRST MISSING:", missing[:5], flush=True)
            if hits:
                print("  FIRST WALL HITS:", hits[:5], flush=True)
            assert not missing and not hits and max_step <= 0.165, (
                f"Walk check failed on {route['name']} {direction} (max_step={max_step:.3f}m)"
            )

    door_by_id = {d["id"]: d for d in doors}
    for dc in spec.get("door_checks", []):
        d = door_by_id[dc["name"]]
        p0, p1 = dc["from"], dc["to"]
        mid_b = [
            0.5 * (d["barrier"][0][0] + d["barrier"][1][0]),
            0.5 * (d["barrier"][0][1] + d["barrier"][1][1]),
        ]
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
        print(
            f"DOOR [{dc['name']:20s}]: dist={dist_from:.2f}m closed_block={closed_hit} "
            f"open_clear={not open_hit} -> {'PASS' if ok else 'FAIL!'}",
            flush=True,
        )
        assert ok, f"Interactive door check failed: {dc['name']}"

    for b in spec["barriers"]:
        p0, p1 = b["from"], b["to"]
        blocked = False
        for s in range(1, 21):
            f = s / 20.0
            x = p0[0] + (p1[0] - p0[0]) * f
            y = p0[1] + (p1[1] - p0[1]) * f
            if wall_blocked(wall_tris, x, y, p0[2], r=0.28)[0]:
                blocked = True
                break
        print(f"BARRIER [{b['name']:28s}]: {'BLOCKED (PASS)' if blocked else 'OPEN (FAIL!)'}", flush=True)
        assert blocked, f"Barrier not blocked: {b['name']}"

    print("ALL WALKABILITY, INTERACTIVE DOOR & BARRIER CHECKS PASSED!", flush=True)


# ---------------------------------------------------------------------------
# 5. Cycles OPTIX BEFORE/AFTER Contact Sheet Renderer (under GPU lock!)
# ---------------------------------------------------------------------------
BLENDER_RENDER_HELPER = r'''
import json, math, sys
from pathlib import Path
import bpy
from mathutils import Vector

arch = Path(sys.argv[sys.argv.index('--') + 1])
out_dir = Path(sys.argv[sys.argv.index('--') + 2])
legacy_glb = Path(sys.argv[sys.argv.index('--') + 3])
samples = int(sys.argv[sys.argv.index('--') + 4])
out_dir.mkdir(parents=True, exist_ok=True)

def configure_cycles(scene, w=800, h=600, spp=36):
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == 'OPTIX')
        scene.cycles.device = 'GPU'
    except Exception:
        scene.cycles.device = 'CPU'
    scene.cycles.samples = spp
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.render.use_persistent_data = False
    scene.render.use_simplify = True
    if hasattr(scene.cycles, 'texture_limit'):
        scene.cycles.texture_limit = '512'
    if hasattr(scene.cycles, 'texture_limit_render'):
        scene.cycles.texture_limit_render = '512'
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 6
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'None'

def set_world(scene, dusk=False, exposure=0.0):
    scene.view_settings.exposure = exposure
    w = bpy.data.worlds.new('_ProofWorld')
    scene.world = w
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld')
    bg = nt.nodes.new('ShaderNodeBackground')
    if dusk:
        bg.inputs['Color'].default_value = (0.042, 0.082, 0.165, 1.0)
        bg.inputs['Strength'].default_value = 0.52
        nt.links.new(bg.outputs['Background'], out.inputs['Surface'])
    else:
        sky = nt.nodes.new('ShaderNodeTexSky')
        sky.sky_type = 'MULTIPLE_SCATTERING'
        if hasattr(sky, 'sun_disc'):
            sky.sun_disc = True
        if hasattr(sky, 'sun_elevation'):
            sky.sun_elevation = math.radians(34.0)
        if hasattr(sky, 'sun_rotation'):
            sky.sun_rotation = math.radians(-36.0)
        if hasattr(sky, 'air_density'):
            sky.air_density = 1.1
        if hasattr(sky, 'dust_density'):
            sky.dust_density = 0.8
        bg.inputs['Strength'].default_value = 0.42
        nt.links.new(sky.outputs['Color'], bg.inputs['Color'])
        nt.links.new(bg.outputs['Background'], out.inputs['Surface'])

def add_ground(size=140.0):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, -0.005))
    g = bpy.context.active_object
    g.name = '_ProofGround'
    m = bpy.data.materials.new('_GroundMat')
    bsdf = m.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (0.28, 0.34, 0.22, 1.0)
    bsdf.inputs['Roughness'].default_value = 0.90
    g.data.materials.append(m)
    return g

def render_cam(scene, name, loc, target, lens=32.0, out_file=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.05
    cd.clip_end = 450.0
    co = bpy.data.objects.new(name, cd)
    bpy.context.collection.objects.link(co)
    co.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    co.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    scene.camera = co
    scene.render.filepath = str(out_file)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(co, do_unlink=True)

# 1. BEFORE: Legacy Tripo cooked GLB
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
add_ground()
configure_cycles(bpy.context.scene, 800, 600, max(20, samples // 2))
set_world(bpy.context.scene, dusk=False, exposure=-0.35)
render_cam(bpy.context.scene, 'BeforeCam', (10.0, -50.0, 14.5), (0.0, 0.0, 13.5), lens=35.0,
           out_file=out_dir / '01_before_legacy.png')

# 2. AFTER: Furnished `maison.blend` + interactive doors mounted!
bpy.ops.wm.open_mainfile(filepath=str(arch / 'maison.blend'))
doors_doc = json.loads((arch / 'doors.json').read_text(encoding='utf8'))
for d in doors_doc['doors']:
    before_objs = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(d['glb']))
    for o in [x for x in bpy.context.scene.objects if x not in before_objs and x.type == 'MESH']:
        piv = Vector(d['pivot'])
        yaw = math.radians(d['closed_yaw_deg'])
        if d['id'] == 'main_entry':
            yaw += math.radians(-20.0)
        o.location = piv
        o.rotation_euler = (0.0, 0.0, yaw)
        for i, slot in enumerate(o.material_slots):
            if slot.material:
                base = slot.material.name.split('.')[0]
                if base in bpy.data.materials:
                    o.material_slots[i].material = bpy.data.materials[base]

add_ground()

# Warm interior practical lights across all 9 storeys so ring chandeliers & interiors glow warmly!
proof_lights = []
floors_z = [0.25, 3.695, 6.495, 9.295, 12.095, 14.895, 17.695, 20.495, 23.295]
for lvl, z_fl in enumerate(floors_z):
    z_l = z_fl + (2.85 if lvl == 0 else (2.55 if lvl == 8 else 2.25))
    e_p = 950.0 if lvl in (0, 1, 2, 8) else 700.0
    for si, (lx, ly) in enumerate([(0.0, -3.5), (-3.6, -1.6), (3.6, -1.6)]):
        ld = bpy.data.lights.new(f'_PL_{lvl}_{si}', 'POINT')
        ld.energy = e_p
        ld.color = (1.0, 0.74, 0.42)
        ld.shadow_soft_size = 0.85
        lo = bpy.data.objects.new(f'_PL_{lvl}_{si}', ld)
        lo.location = (lx, ly, z_l)
        bpy.context.collection.objects.link(lo)
        proof_lights.append(lo)

configure_cycles(bpy.context.scene, 800, 600, samples)
set_world(bpy.context.scene, dusk=False, exposure=-0.35)

# Tile 2: AFTER Exterior Front Hero Day (matching ribbon_helix-clean.png camera!)
render_cam(bpy.context.scene, 'AfterFront', (8.0, -50.5, 14.5), (0.0, 0.0, 13.5), lens=35.0,
           out_file=out_dir / '02_after_front_day.png')

# Tile 3: AFTER Rear-Left High 3/4 Day (360-deg continuous helix + gleaming blue PV dome!)
render_cam(bpy.context.scene, 'AfterRearCrown', (-25.0, 38.0, 31.0), (0.0, 0.0, 14.8), lens=35.0,
           out_file=out_dir / '03_after_rear_pv_crown.png')

# Tile 4: AFTER Dusk Helical Glow (continuous golden LED helix + 9 floors of glowing ring chandeliers!)
set_world(bpy.context.scene, dusk=True, exposure=0.45)
for lo in proof_lights:
    lo.data.energy *= 1.90
render_cam(bpy.context.scene, 'AfterDusk', (-12.5, -50.0, 14.2), (0.0, 0.0, 13.5), lens=35.0,
           out_file=out_dir / '04_after_dusk_helix.png')

# Tile 5: AFTER Interior 1F Grand Collective Lobby (Walker eye height Z = 1.93 m!)
set_world(bpy.context.scene, dusk=False, exposure=-0.42)
for lo in proof_lights:
    lo.data.energy *= 0.55
render_cam(bpy.context.scene, 'Int1F', (1.10, -6.50, 1.93), (-2.20, -1.80, 1.55), lens=24.0,
           out_file=out_dir / '05_interior_1f_lobby.png')

# Tile 6: AFTER Interior 2F Showcase Apartment + Kitchenette + Helical Balcony Door (Walker eye Z = 5.43 m!)
render_cam(bpy.context.scene, 'Int2F', (3.10, -1.80, 5.43), (-2.20, -3.40, 4.75), lens=23.0,
           out_file=out_dir / '06_interior_2f_apt.png')

print('PROOF_RENDERS_DONE', flush=True)
'''


def render_proof_sheet(arch: Path, sheet_out: Path, samples: int = 48):
    from PIL import Image, ImageDraw, ImageFont

    frames_dir = arch / "_proof_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    helper_py = frames_dir / "_render_proof.py"
    helper_py.write_text(BLENDER_RENDER_HELPER, encoding="utf8")

    with gpu_lock(GPU_LOCK_PATH, owner="c2b-ribbon-helix-review"):
        subprocess.run(
            [
                str(BLENDER_EXE), "-b", "-t", "4", "--factory-startup", "--python-exit-code", "1",
                "--python", str(helper_py), "--",
                str(arch), str(frames_dir), str(LEGACY_COOKED_GLB), str(samples),
            ],
            check=True,
        )

    tiles = [
        ("01_before_legacy.png",       "BEFORE — Legacy Tripo Reduced (56k tris, baked atlas)"),
        ("02_after_front_day.png",     "AFTER — AAA 9-Storey Ribbon Helix (Front Hero Day)"),
        ("03_after_rear_pv_crown.png", "AFTER — Rear 360° Helix & Coupled Blue Solar PV Dome"),
        ("04_after_dusk_helix.png",    "AFTER — Dusk Helical LED Coves & 9-Floor Ring Chandeliers"),
        ("05_interior_1f_lobby.png",   "AFTER — 1F Grand Collective Lobby, Lounge & Curved Stair"),
        ("06_interior_2f_apt.png",     "AFTER — 2F Walkable Show Apartment & Helical Balcony"),
    ]
    tw, th = 800, 600
    bar = 42
    cols, rows = 3, 2
    canvas = Image.new("RGB", (cols * tw, rows * (th + bar)), (18, 20, 24))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22)
    except Exception:
        font = ImageFont.load_default()

    for idx, (fname, title) in enumerate(tiles):
        r, c = divmod(idx, cols)
        x0, y0 = c * tw, r * (th + bar)
        img = Image.open(frames_dir / fname).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        draw.rectangle([x0, y0, x0 + tw, y0 + bar], fill=(24, 30, 36))
        draw.text((x0 + 16, y0 + 9), title, fill=(240, 242, 245), font=font)
        canvas.paste(img, (x0, y0 + bar))

    sheet_out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(sheet_out, quality=95)
    print(f"WROTE PROOF CONTACT SHEET: {sheet_out}", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("arch", type=Path)
    p.add_argument("--allow-unbaked", action="store_true")
    p.add_argument("--render-proof", type=Path, default=None)
    p.add_argument("--samples", type=int, default=48)
    a = p.parse_args()
    arch = a.arch.resolve()
    meta = check_contract(arch, allow_unbaked=a.allow_unbaked)
    check_mesh_and_pv_5lods(arch)
    check_human_scale(arch, meta, allow_unbaked=a.allow_unbaked)
    check_walk_and_doors(arch)
    if a.render_proof:
        render_proof_sheet(arch, a.render_proof.resolve(), samples=a.samples)
    print("ALL RIBBON_HELIX GATES PASSED (0 ERRORS)!", flush=True)


if __name__ == "__main__":
    main()
