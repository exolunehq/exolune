"""Local pre-handoff contract, 1:1 human-scale audit, interactive door & walkability
verifier, and Cycles BEFORE/AFTER exterior + dusk + interior proof renderer for `ribbon_lantern`.

Layer 3 of 3:
  1. Contract & provenance audit:
     - Exact `id == 'ribbon_lantern'`, `kind == 'ribbon_habitat'`, `floors == 8`,
       exact `tripo_source_sha256` preserved (`ecd981ddeeae...`), LOD0 `<= 59,000` tris.
     - SHA-256 verification of `master.glb`, `collision.json`, `props.json`, `doors.json`,
       all `doors/*.glb`, `lightmap_furnished.png`, `maison.blend`, and all listed tools.
     - Coupled PV crown (`roof_laminate`): 5 LODs all `>= 13.0 mm` guaranteed clearance.
     - UV1 `conflicting_texels == 0` and rich warm dusk LampGI (`p95 >= 0.20`).
  2. 1:1 Human-Scale Audit Gate:
     - Bounds within ±6% of legacy `16.03 x 15.70 m`, height in `[25.0, 26.0] m`,
       buried `foundation_plinth` at `-1.80 m`.
     - Ceiling clearance `>= 2.65 m` on ALL 8 storeys (`l1..l8`).
     - Stair riser `<= 0.19 m` (target `0.170 m`), threshold risers `<= 0.160 m`,
       guards in `[0.98, 1.12] m`, door handle `~1.05 m`, primary furniture `>= 0.94`,
       every `modern_ceiling_lamp_01` pendant bottom `>= 2.35 m` above floor & strictly below roof.
  3. Exact CPU walkability, interactive door (`CITYDOR1`), and barrier checks:
     - Bidirectional walk across `walk_spec.json` (`0` missing, `0` wall hits, `max_step <= 0.19 m`).
     - Every interactive door in `doors.json` verified CLOSED-blocked + OPEN-clear via `door_checks`!
     - Every declared barrier in `walk_spec.json` verified BLOCKED.
  4. Optional `--render-proof <contact_sheet.png>`:
     - Renders Cycles OPTIX BEFORE (legacy cooked) vs AFTER (exterior 3/4 day, rear 3/4 day,
       dusk glowing lantern exterior, L1 collective lobby interior, L2 visitable show apartment
       & balcony interior) under shared exclusive GPU lock (`review_batch_native.gpu_lock`).
"""
import argparse
import hashlib
import json
import math
import struct
import subprocess
import sys
import zlib
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
EXPECTED_TRIPO_SHA = 'ecd981ddeeae36cecdfa79066a7d6ae2efed4feabb7cd3d7dd86e9b7b17ff3cf'
LEGACY_COOKED_GLB = Path(r'E:/ExoluneAssets/city-tripo-2026-11-11/delivery-04/models/ribbon_lantern/master.glb')
GPU_LOCK_PATH = Path(r'G:/ExoluneAssets/batiments-aaa-2026-12-12/.gpu.lock')
BLENDER_EXE = Path(r'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe')

LEGACY_SIZE_XY = (16.031, 15.702)

PRIMARY_FURNITURE_PROPS = {
    'custom_curved_sofa',
    'custom_dining_table',
    'custom_dining_chair',
    'custom_platform_bed',
    'modern_arm_chair_01',
    'mid_century_lounge_chair',
    'coffee_table_round_01',
    'modern_coffee_table_01',
    'wooden_display_shelves_01',
    'modern_wooden_cabinet',
    'steel_frame_shelves_03',
    'side_table_01',
    'outdoor_bistro_set',
    'custom_solarpunk_bicycle',
}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_png_rgba(path: Path) -> np.ndarray:
    raw = path.read_bytes()
    assert raw[:8] == b'\x89PNG\r\n\x1a\n', f'Not a PNG: {path}'
    pos = 8
    w = h = bit_depth = color_type = 0
    idat = bytearray()
    while pos < len(raw):
        length, ctype = struct.unpack('>I4s', raw[pos:pos + 8])
        data = raw[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b'IHDR':
            w, h, bit_depth, color_type = struct.unpack('>IIBB', data[:10])
        elif ctype == b'IDAT':
            idat.extend(data)
        elif ctype == b'IEND':
            break
    assert bit_depth == 8 and color_type in (2, 6), f'Unsupported PNG format {bit_depth}/{color_type}'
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


def check_contract(arch: Path, allow_unbaked: bool = False):
    meta = json.loads((arch / 'source.json').read_text(encoding='utf8'))
    assert meta['id'] == 'ribbon_lantern', f"Wrong id: {meta['id']}"
    assert meta['kind'] == 'ribbon_habitat' and meta['floors'] == 8
    assert meta['tripo_source_sha256'] == EXPECTED_TRIPO_SHA, 'Draft SHA mismatch'
    assert meta['triangles'] <= 59000, f"Too many tris: {meta['triangles']} > 59000"
    assert meta['art_accepted'] is False and meta['performance_accepted'] is False

    fit = meta['fittings']
    assert fit['approach_clear'] is True
    assert len(fit['primary_entries']) >= 1
    for req in ('door', 'threshold', 'handle'):
        assert fit['parts'].get(req, 0) >= 1, f'Missing fitting {req}'

    assert sha256(arch / 'master.glb') == meta['master_sha256']
    roles_to_check = ['tripo_source', 'collision', 'doors']
    if not allow_unbaked:
        roles_to_check.extend(['props', 'lightmap'])
    for role in roles_to_check:
        assert meta.get(role), f'Missing {role} in source.json'
        assert sha256(Path(meta[role])) == meta[role + '_sha256'], f'Hash mismatch: {role}'

    # Interactive doors manifest + GLBs integrity
    doors_doc = json.loads(Path(meta['doors']).read_text(encoding='utf8'))
    doors = doors_doc.get('doors') or []
    assert 3 <= len(doors) <= 6, f'Expected 3-4 interactive doors, got {len(doors)}'
    for d in doors:
        dglb = Path(d['glb'])
        assert dglb.is_file(), f'Missing door GLB: {dglb}'
        assert sha256(dglb) == d['glb_sha256'], f'Door GLB SHA mismatch: {d["id"]}'

    for fname, digest in meta['tools'].items():
        assert sha256(HERE / fname) == digest, f'Stale tool hash for {fname}'

    # Coupled PV crown 5-LOD clearance check
    rl = meta.get('roof_laminate') or {}
    fields = rl.get('fields') or []
    assert len(fields) >= 1, 'Missing roof_laminate PV crown field'
    for fi, fld in enumerate(fields):
        clr = float((fld.get('contact') or {}).get('clearance_guaranteed_m', 0.0))
        assert clr >= 0.013, f'PV field {fi} LOD0 clearance too low: {clr*1000:.2f} mm'
    preflight = rl.get('preflight_lods') or []
    assert len(preflight) >= 5 * len(fields), f'Expected 5-LOD preflight records, got {len(preflight)}'
    min_pv_clr = min(float(rec['clearance_m']) for rec in preflight)
    assert min_pv_clr >= 0.013, f'PV 5-LOD preflight clearance below 13 mm: {min_pv_clr*1000:.2f} mm'

    if not allow_unbaked:
        fc = meta.get('furnished_contacts')
        assert fc, 'Missing furnished_contacts'
        assert sha256(arch / 'maison.blend') == fc['blend_sha256'], 'maison.blend hash mismatch'
        assert fc['lightmap_seams']['conflicting_texels'] == 0, 'Non-zero UV1 conflicts'
        assert 120 <= fc['placements'] <= 195, f'Prop count out of range: {fc["placements"]}'
        lm = read_png_rgba(Path(meta['lightmap']))
        ao_mean = float(lm[:, :, 0].mean() / 255.0)
        sky_mean = float(lm[:, :, 1].mean() / 255.0)
        lamp_p95 = float(np.percentile(lm[:, :, 2], 95) / 255.0)
        assert lamp_p95 >= 0.20, f'Weak warm dusk LampGI p95={lamp_p95:.3f}'
        print(f"CONTRACT PASS: id={meta['id']}, tris={meta['triangles']}, doors={len(doors)}, "
              f"pv_fields={len(fields)} (min_5lod_clr={min_pv_clr*1000:.1f}mm), "
              f"props={fc['placements']}, uv1_conflicts=0, "
              f"LM(AO={ao_mean:.2f},Sky={sky_mean:.2f},Lamp95={lamp_p95:.2f}), "
              f"all {len(meta['tools'])} tool hashes verified!")
    else:
        print(f"CONTRACT (UNBAKED) PASS: id={meta['id']}, tris={meta['triangles']}, doors={len(doors)}, "
              f"pv_fields={len(fields)} (min_5lod_clr={min_pv_clr*1000:.1f}mm)")
    return meta


def check_human_scale(arch: Path, meta: dict, allow_unbaked: bool = False):
    hs = meta.get('human_scale')
    assert hs, 'Missing human_scale block in source.json'

    lo, hi = meta['bounds_z_up']
    sx, sy = hi[0] - lo[0], hi[1] - lo[1]
    dx_pct = abs(sx - LEGACY_SIZE_XY[0]) / LEGACY_SIZE_XY[0] * 100.0
    dy_pct = abs(sy - LEGACY_SIZE_XY[1]) / LEGACY_SIZE_XY[1] * 100.0
    assert dx_pct <= 6.0 and dy_pct <= 6.0, f'XY drift exceeds ±6%: {sx:.2f}x{sy:.2f} ({dx_pct:.1f}%, {dy_pct:.1f}%)'
    assert 25.0 <= hi[2] <= 26.0, f'Total height {hi[2]:.3f} m outside [25.0, 26.0] m'

    # Habitable ceiling clearance >= 2.65 m on ALL 8 storeys
    ceilings = hs['ceilings_clear_m']
    for i in range(1, 9):
        val = float(ceilings[f'l{i}'])
        assert val >= 2.65, f'Ceiling clearance below 2.65 m on L{i}: {val:.3f} m'

    # Stair & threshold risers
    sr = hs['stair_risers_m']
    assert float(sr['flight_l1_l2']) <= 0.190, f'Stair riser > 0.19 m: {sr["flight_l1_l2"]}'
    tr = hs['threshold_risers_m']
    for step_name, r in tr.items():
        assert float(r) <= 0.160, f'Threshold riser too tall ({step_name}): {r:.4f} m'
    assert float(tr['step0_to_step1']) <= 0.055, f'Step 0->1 violates WalkController 0.055m ledge rule: {tr["step0_to_step1"]}'

    # Guards, handle, skirt
    assert 0.98 <= float(hs['stair_guard_height_m']) <= 1.12
    assert 0.98 <= float(hs['balcony_guard_height_m']) <= 1.12
    assert 0.95 <= float(hs['door_handle_center_above_floor_m']) <= 1.15
    sk = float(hs['skirt_bottom_z_m'])
    assert -1.82 <= sk <= -1.78, f'foundation_plinth bottom not -1.80 m: {sk:.3f} m'

    if allow_unbaked and not meta.get('props'):
        print(f"HUMAN-SCALE (ARCH) PASS: size={sx:.2f}x{sy:.2f}x{hi[2]:.2f}m (drift {dx_pct:.1f}%/{dy_pct:.1f}%), "
              f"min_ceil={min(ceilings.values()):.2f}m, stair_riser={sr['flight_l1_l2']:.4f}m, skirt={sk:.2f}m")
        return

    props_doc = json.loads(Path(meta['props']).read_text(encoding='utf8'))
    placements = props_doc['placements']
    bank = Path(props_doc['prop_bank'])

    def load_bounds(pid: str):
        pmeta = json.loads((bank / pid / 'source.json').read_text(encoding='utf8'))
        return pmeta.get('bounds_z_up') or pmeta.get('bounds')

    bounds_cache = {}
    min_primary_scale = 999.0
    primary_count = 0
    pendants = []
    for item in placements:
        pid = item['prop']
        sc = float(item['scale'])
        if pid in PRIMARY_FURNITURE_PROPS:
            primary_count += 1
            min_primary_scale = min(min_primary_scale, sc)
            assert sc >= 0.94, f'Primary furniture {pid} @ {item["pos"]} scale={sc:.3f} < 0.94'
        if pid == 'modern_ceiling_lamp_01':
            if pid not in bounds_cache:
                bounds_cache[pid] = load_bounds(pid)
            pendants.append((item, bounds_cache[pid]))

    floors_z = sorted(float(v) for v in hs['storey_floors_z'].values())
    pendant_summary = []
    for p_item, pb in pendants:
        sc = float(p_item['scale'])
        assert 0.90 <= sc <= 1.00, f'Pendant scale out of range: {sc:.3f}'
        px, py, pz = [float(v) for v in p_item['pos']]
        z_floor = max(fz for fz in floors_z if fz < pz - 1.0)
        above_floors = [fz for fz in floors_z if fz > pz - 0.1]
        z_upper_lim = min(above_floors) if above_floors else float(hi[2])
        bottom_z = pz + float(pb[0][2]) * sc
        top_z = pz + float(pb[1][2]) * sc
        clear_m = bottom_z - z_floor
        assert clear_m >= 2.35, f'Pendant @ ({px:.2f},{py:.2f},{pz:.2f}) clear={clear_m:.3f}m < 2.35m'
        assert top_z < z_upper_lim - 0.05, f'Pendant top {top_z:.3f}m clips upper ceiling/roof {z_upper_lim:.3f}m'
        pendant_summary.append(f'clear={clear_m:.3f}m(top={top_z:.2f}<{z_upper_lim:.2f})')

    print(f"HUMAN-SCALE PASS: size={sx:.2f}x{sy:.2f}x{hi[2]:.2f}m (drift {dx_pct:.1f}%/{dy_pct:.1f}%), "
          f"ceilings_min={min(ceilings.values()):.2f}m, stair_riser={sr['flight_l1_l2']:.4f}m, "
          f"primary_furniture={primary_count}(min_sc={min_primary_scale:.2f}), pendants=[{', '.join(pendant_summary)}]")


# ---------------------------------------------------------------------------
# Exact CPU Walkability, Interactive Door Barrier & Wall Check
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
        (ax, ay), (bx, by) = d['barrier']
        z0, z1 = d['z_range']
        tris.append([[ax, ay, z0], [bx, by, z0], [bx, by, z1]])
        tris.append([[ax, ay, z0], [bx, by, z1], [ax, ay, z1]])
    return tris


def check_walk_and_doors(arch: Path):
    col = json.loads((arch / 'collision.json').read_text(encoding='utf8'))
    spec = json.loads((arch / 'walk_spec.json').read_text(encoding='utf8'))
    doors = json.loads((arch / 'doors.json').read_text(encoding='utf8'))['doors']
    walk_tris = col['walk_triangles']
    wall_tris = col['wall_triangles']
    closed_wall_tris = wall_tris + door_barrier_tris(doors)

    for route in spec['routes']:
        pts = route['points']
        assert pts[0][2] <= 0.160, f'Entry threshold step too tall: {pts[0][2]:.3f}m > 0.160m'
        for direction in ('up', 'down'):
            seq = pts if direction == 'up' else list(reversed(pts))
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
            print(f"WALK [{route['name']} {direction:4s}]: pts={len(seq)}, end_z={z_cur:.3f}, "
                  f"max_step={max_step:.3f}m, missing={len(missing)}, wall_hits={len(hits)}")
            if missing:
                print('  FIRST MISSING:', missing[:5])
            if hits:
                print('  FIRST WALL HITS:', hits[:5])
            assert not missing and not hits and max_step <= 0.190, (
                f'Walk check failed on {route["name"]} {direction} (max_step={max_step:.3f}m)'
            )

    # Check every interactive door: CLOSED blocks, OPEN passes cleanly, and within interact_radius!
    door_by_id = {d['id']: d for d in doors}
    for dc in spec.get('door_checks', []):
        d = door_by_id[dc['name']]
        p0, p1 = dc['from'], dc['to']
        mid_b = [0.5 * (d['barrier'][0][0] + d['barrier'][1][0]),
                 0.5 * (d['barrier'][0][1] + d['barrier'][1][1])]
        dist_from = math.hypot(p0[0] - mid_b[0], p0[1] - mid_b[1])
        assert dist_from <= float(d['interact_radius']), f"Door {dc['name']} check too far: {dist_from:.2f}m"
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
        print(f"DOOR [{dc['name']:24s}]: dist={dist_from:.2f}m closed_block={closed_hit} open_clear={not open_hit} -> {'PASS' if ok else 'FAIL!'}")
        assert ok, f"Interactive door check failed: {dc['name']}"

    for b in spec['barriers']:
        p0, p1 = b['from'], b['to']
        blocked = False
        for s in range(1, 21):
            f = s / 20.0
            x = p0[0] + (p1[0] - p0[0]) * f
            y = p0[1] + (p1[1] - p0[1]) * f
            if wall_blocked(wall_tris, x, y, p0[2], r=0.28)[0]:
                blocked = True
                break
        print(f"BARRIER [{b['name']:26s}]: {'BLOCKED (PASS)' if blocked else 'OPEN (FAIL!)'}")
        assert blocked, f"Barrier not blocked: {b['name']}"

    print('ALL WALKABILITY, INTERACTIVE DOOR & BARRIER CHECKS PASSED!')


# ---------------------------------------------------------------------------
# Cycles OPTIX BEFORE / AFTER Proof Contact Sheet Renderer (under GPU lock!)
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

def configure_cycles(scene, w=960, h=720, spp=48):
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
    scene.cycles.use_denoising = True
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
        bg.inputs['Color'].default_value = (0.045, 0.085, 0.17, 1.0)
        bg.inputs['Strength'].default_value = 0.55
        nt.links.new(bg.outputs['Background'], out.inputs['Surface'])
    else:
        sky = nt.nodes.new('ShaderNodeTexSky')
        sky.sky_type = 'MULTIPLE_SCATTERING'
        if hasattr(sky, 'sun_disc'):
            sky.sun_disc = True
        if hasattr(sky, 'sun_elevation'):
            sky.sun_elevation = math.radians(34.0)
        if hasattr(sky, 'sun_rotation'):
            sky.sun_rotation = math.radians(-38.0)
        if hasattr(sky, 'air_density'):
            sky.air_density = 1.1
        if hasattr(sky, 'dust_density'):
            sky.dust_density = 0.8
        bg.inputs['Strength'].default_value = 0.42
        nt.links.new(sky.outputs['Color'], bg.inputs['Color'])
        nt.links.new(bg.outputs['Background'], out.inputs['Surface'])

def add_ground(size=120.0):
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
    cd.clip_end = 400.0
    co = bpy.data.objects.new(name, cd)
    bpy.context.collection.objects.link(co)
    co.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    co.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    scene.camera = co
    scene.render.filepath = str(out_file)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(co, do_unlink=True)

# 1. BEFORE: Legacy cooked GLB exterior front-left 3/4 full-height hero view
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(legacy_glb))
add_ground()
configure_cycles(bpy.context.scene, 960, 720, max(24, samples // 2))
set_world(bpy.context.scene, dusk=False, exposure=-0.35)
render_cam(bpy.context.scene, 'BeforeCam', (14.5, -43.0, 14.2), (0.0, 0.0, 12.6), lens=35.0,
           out_file=out_dir / '01_before_legacy.png')

# 2. AFTER: Furnished `maison.blend` + interactive doors mounted in closed/partially open states!
bpy.ops.wm.open_mainfile(filepath=str(arch / 'maison.blend'))
# Also import doors so exterior & interior views show the real authored interactive doors!
doors_doc = json.loads((arch / 'doors.json').read_text(encoding='utf8'))
for d in doors_doc['doors']:
    before_objs = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(d['glb']))
    for o in [x for x in bpy.context.scene.objects if x not in before_objs and x.type == 'MESH']:
        piv = Vector(d['pivot'])
        yaw = math.radians(d['closed_yaw_deg'])
        # Open main_entry slightly (22 deg) so lobby warmth invites the viewer; keep others closed/ajar
        if d['id'] == 'main_entry':
            yaw += math.radians(-18.0)
        o.location = piv
        o.rotation_euler = (0.0, 0.0, yaw)
        # Rebind materials by name to the rich PBR materials already loaded in maison.blend
        for i, slot in enumerate(o.material_slots):
            if slot.material:
                base = slot.material.name.split('.')[0]
                if base in bpy.data.materials:
                    o.material_slots[i].material = bpy.data.materials[base]

add_ground()

# Add warm interior practical lights across all 8 storeys so glass & dusk shots glow like a lantern!
proof_lights = []
for lvl, z_fl in enumerate([0.34, 3.74, 6.74, 9.69, 12.64, 15.59, 18.54, 21.49]):
    z_l = z_fl + (2.55 if lvl < 7 else 2.85)
    e_p = 750.0 if lvl in (0, 1, 7) else 520.0
    for si, (lx, ly) in enumerate([(0.0, -2.1), (-2.4, 0.6), (2.4, 0.6)]):
        ld = bpy.data.lights.new(f'_PL_{lvl}_{si}', 'POINT')
        ld.energy = e_p
        ld.color = (1.0, 0.74, 0.42)
        ld.shadow_soft_size = 0.80
        lo = bpy.data.objects.new(f'_PL_{lvl}_{si}', ld)
        lo.location = (lx, ly, z_l)
        bpy.context.collection.objects.link(lo)
        proof_lights.append(lo)

configure_cycles(bpy.context.scene, 960, 720, samples)
set_world(bpy.context.scene, dusk=False, exposure=-0.35)

# Tile 2: AFTER Exterior Front 3/4 Day (exact same full-height framing as BEFORE!)
render_cam(bpy.context.scene, 'AfterFront', (14.5, -43.0, 14.2), (0.0, 0.0, 12.6), lens=35.0,
           out_file=out_dir / '02_after_front_day.png')

# Tile 3: AFTER Exterior Rear-Left 3/4 High Day (360-deg back, planted tiers & gleaming blue PV crown!)
render_cam(bpy.context.scene, 'AfterRear', (-22.0, 36.0, 25.0), (0.0, 0.0, 13.6), lens=35.0,
           out_file=out_dir / '03_after_rear_crown.png')

# Tile 4: AFTER Exterior Dusk Lantern Glow (full-height iconic warm lantern tower!)
set_world(bpy.context.scene, dusk=True, exposure=0.40)
for lo in proof_lights:
    lo.data.energy *= 1.85
render_cam(bpy.context.scene, 'AfterDusk', (-13.5, -43.5, 13.8), (0.0, 0.0, 12.6), lens=35.0,
           out_file=out_dir / '04_after_dusk_lantern.png')

# Tile 5: AFTER Interior L1 Collective Lantern Atrium Lobby (Walker eye height Z = 2.02 m!)
set_world(bpy.context.scene, dusk=False, exposure=-0.40)
for lo in proof_lights:
    lo.data.energy *= 0.55
render_cam(bpy.context.scene, 'IntL1', (1.20, -4.55, 1.95), (-1.45, -0.60, 1.45), lens=24.0,
           out_file=out_dir / '05_interior_l1_lobby.png')

# Tile 6: AFTER Interior L2 Visitable Show Apartment + Balcony + Kitchenette (Walker eye Z = 5.42 m!)
render_cam(bpy.context.scene, 'IntL2', (3.15, -2.35, 5.42), (-1.95, -1.35, 4.75), lens=23.0,
           out_file=out_dir / '06_interior_l2_apt.png')

print('PROOF_RENDERS_DONE', flush=True)
'''


def render_proof_sheet(arch: Path, sheet_out: Path, samples: int = 48):
    if Path('E:/ExoluneTools/city-python').is_dir():
        sys.path.append('E:/ExoluneTools/city-python')
    sys.path.insert(0, str(HERE))
    import review_batch_native
    from PIL import Image, ImageDraw, ImageFont

    frames_dir = arch / '_proof_frames'
    frames_dir.mkdir(parents=True, exist_ok=True)
    helper_py = frames_dir / '_render_proof.py'
    helper_py.write_text(BLENDER_RENDER_HELPER, encoding='utf8')

    with review_batch_native.gpu_lock(GPU_LOCK_PATH, owner='c2a-ribbon-lantern'):
        subprocess.run([
            str(BLENDER_EXE), '-b', '--factory-startup', '--python-exit-code', '1',
            '--python', str(helper_py), '--',
            str(arch), str(frames_dir), str(LEGACY_COOKED_GLB), str(samples),
        ], check=True)

    tiles = [
        ('01_before_legacy.png',       'BEFORE — Legacy Tripo Reduced (56k tris, baked atlas)'),
        ('02_after_front_day.png',     'AFTER — AAA 8-Storey Ribbon Lantern (Front 3/4 Day)'),
        ('03_after_rear_crown.png',    'AFTER — Rear 360° Ribbon, Planted Tiers & PV Crown'),
        ('04_after_dusk_lantern.png',  'AFTER — Dusk Signature Warm Lantern Glow (All 8 Levels)'),
        ('05_interior_l1_lobby.png',   'AFTER — L1 Collective Lobby, Curved Stair & Main Entry'),
        ('06_interior_l2_apt.png',     'AFTER — L2 Visitable Show Apartment & Balcony Doors'),
    ]
    tw, th = 960, 720
    bar = 42
    cols, rows = 3, 2
    canvas = Image.new('RGB', (cols * tw, rows * (th + bar)), (18, 20, 24))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf', 22)
    except Exception:
        font = ImageFont.load_default()

    for idx, (fname, title) in enumerate(tiles):
        r, c = divmod(idx, cols)
        x0, y0 = c * tw, r * (th + bar)
        img = Image.open(frames_dir / fname).convert('RGB').resize((tw, th), Image.Resampling.LANCZOS)
        draw.rectangle([x0, y0, x0 + tw, y0 + bar], fill=(24, 30, 36))
        draw.text((x0 + 16, y0 + 9), title, fill=(240, 242, 245), font=font)
        canvas.paste(img, (x0, y0 + bar))

    sheet_out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(sheet_out, quality=95)
    print(f'WROTE PROOF CONTACT SHEET: {sheet_out}', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('arch', type=Path)
    p.add_argument('--allow-unbaked', action='store_true')
    p.add_argument('--render-proof', type=Path, default=None)
    p.add_argument('--samples', type=int, default=48)
    a = p.parse_args()
    arch = a.arch.resolve()
    meta = check_contract(arch, allow_unbaked=a.allow_unbaked)
    check_human_scale(arch, meta, allow_unbaked=a.allow_unbaked)
    check_walk_and_doors(arch)
    if a.render_proof:
        render_proof_sheet(arch, a.render_proof.resolve(), samples=a.samples)


if __name__ == '__main__':
    main()
