"""Local pre-handoff contract, 1:1 human-scale audit, & 3-storey walkability verifier for `shell_tall`.

Checks:
  1. source.json schema, SHA-256 integrity of master.glb, collision.json, props.json,
     lightmap_furnished.png, maison.blend, tripo_source, and all listed tools/city/*.py scripts.
  2. Coupled PV laminates: 2 fields, all 5 LODs >= 13.0 mm clearance.
  3. Hard 1:1 Human-Scale Audit Gate:
     - Habitable ceiling clearance >= 2.65 m in Pavilion, Tower L1, Tower L2, and Tower L3.
     - Primary furniture props scale >= 0.94.
     - Every modern_ceiling_lamp_01 bottom >= 2.05 m above its storey floor (>= 2.20 m outside
       table footprints) and top pos.z strictly below outer roof / upper floor.
     - Stair & threshold risers <= 0.175 m (stair <= 0.168 m, threshold <= 0.16 m);
       stair guard heights in [0.98, 1.12] m; door handle ~1.05 m; skirt bottom -1.80 m.
  4. Exact CPU walkability along walk_spec.json routes (mirroring City::BuildingSurface
     and City::ResolveMovement with r=0.28 m, body Z=[z+0.35, z+1.68], maxStep=0.30 m,
     enforcing max_step <= 0.175 m) and verifies every declared barrier is blocked.
"""
import argparse
import hashlib
import json
import math
import struct
import zlib
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
D03_DRAFT_SHA = '113ad5c4d31326bb6a0a40997cd469c31c04b61632f2e5fa63673af8995ce850'

PRIMARY_FURNITURE_PROPS = {
    'custom_curved_sofa',
    'custom_dining_table',
    'custom_dining_chair',
    'modern_arm_chair_01',
    'mid_century_lounge_chair',
    'coffee_table_round_01',
    'wooden_display_shelves_01',
    'modern_wooden_cabinet',
    'steel_frame_shelves_03',
    'side_table_01',
    'outdoor_bistro_set',
    'custom_solarpunk_bicycle',
}

TABLE_FOOTPRINT_PROPS = {
    'custom_dining_table',
    'coffee_table_round_01',
}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_png_rgba(path: Path) -> np.ndarray:
    """Minimal dependency-free 8-bit RGBA PNG decoder for lightmap LampGI sanity checks."""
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


def check_contract(arch: Path):
    meta = json.loads((arch / 'source.json').read_text(encoding='utf8'))
    assert meta['id'] == 'shell_tall', f"Wrong id: {meta['id']}"
    assert meta['kind'] == 'house' and meta['floors'] == 3
    assert meta['tripo_source_sha256'] == D03_DRAFT_SHA, 'Draft SHA mismatch vs delivery-03'
    assert meta['triangles'] < 60000, f"Too many tris: {meta['triangles']}"
    assert meta['art_accepted'] is False and meta['performance_accepted'] is False
    fit = meta['fittings']
    assert fit['approach_clear'] is True
    assert len(fit['primary_entries']) >= 1
    for req in ('door', 'threshold', 'handle'):
        assert fit['parts'].get(req, 0) >= 1, f'Missing fitting {req}'
    assert sha256(arch / 'master.glb') == meta['master_sha256']
    for role in ('tripo_source', 'props', 'collision', 'lightmap'):
        assert sha256(Path(meta[role])) == meta[role + '_sha256'], f'Hash mismatch: {role}'
    fc = meta.get('furnished_contacts')
    assert fc, 'Missing furnished_contacts'
    assert sha256(arch / 'maison.blend') == fc['blend_sha256'], 'maison.blend hash mismatch'
    assert fc['lightmap_seams']['conflicting_texels'] == 0, 'Non-zero UV1 conflicts'
    for fname, digest in meta['tools'].items():
        assert sha256(HERE / fname) == digest, f'Stale tool hash for {fname}'

    # Coupled PV 5-LOD clearance check (>= 13.0 mm across all 2 fields x 5 LODs)
    rl = meta.get('roof_laminate') or {}
    fields = rl.get('fields') or []
    assert len(fields) == 2, f'Expected 2 PV fields, got {len(fields)}'
    for fi, fld in enumerate(fields):
        clr = float((fld.get('contact') or {}).get('clearance_guaranteed_m', 0.0))
        assert clr >= 0.013, f'PV field {fi} LOD0 clearance too low: {clr*1000:.2f}mm'
    preflight = rl.get('preflight_lods') or []
    assert len(preflight) >= 10, f'Expected 10 PV preflight LOD records (2x5), got {len(preflight)}'
    min_pv_clr = min(float(rec['clearance_m']) for rec in preflight)
    assert min_pv_clr >= 0.013, f'PV 5-LOD preflight clearance below 13mm: {min_pv_clr*1000:.2f}mm'

    # Warm dusk LampGI sanity check on final lightmap
    lm_path = Path(meta['lightmap'])
    lm = read_png_rgba(lm_path)
    ao_mean = float(lm[:, :, 0].mean() / 255.0)
    sky_mean = float(lm[:, :, 1].mean() / 255.0)
    lamp_p95 = float(np.percentile(lm[:, :, 2], 95) / 255.0)
    assert lamp_p95 >= 0.20, f'Weak warm dusk LampGI p95={lamp_p95:.3f}'

    print(f"CONTRACT PASS: id={meta['id']}, tris={meta['triangles']}, "
          f"pv_fields={len(fields)} (min_5lod_clr={min_pv_clr*1000:.1f}mm), "
          f"props={fc['placements']}, uv1_conflicts=0, "
          f"LM(AO={ao_mean:.2f},Sky={sky_mean:.2f},Lamp95={lamp_p95:.2f}), "
          f"all {len(meta['tools'])} tool hashes verified!")
    return meta


def check_human_scale(arch: Path, meta: dict):
    """Hard 1:1 human-scale audit gate (ceilings, furniture, pendants, stairs, guards, skirt)."""
    hs = meta.get('human_scale')
    assert hs, 'Missing human_scale block in source.json'

    lo, hi = meta['bounds_z_up']
    assert hi[2] >= 10.80, f'Building height too short for V8 1.22x calibration: {hi[2]:.3f}m'

    # 1. Habitable ceiling clearance >= 2.65 m in ALL 4 habitable spaces
    ceilings = hs['ceilings_clear_m']
    for room in ('pavilion', 'tower_l1', 'tower_l2', 'tower_l3'):
        val = float(ceilings[room])
        assert val >= 2.65, f'Ceiling clearance below 2.65m in {room}: {val:.3f}m'

    # 2. Stair & threshold risers <= 0.175 m (stair <= 0.168 m, threshold <= 0.160 m)
    sr = hs['stair_risers_m']
    for fl in ('flight_1', 'flight_2'):
        r = float(sr[fl])
        assert r <= 0.168, f'Stair riser too tall on {fl}: {r:.4f}m > 0.168m'
    tr = hs['threshold_risers_m']
    for step_name, r in tr.items():
        assert float(r) <= 0.160, f'Threshold riser too tall ({step_name}): {r:.4f}m > 0.160m'

    # 3. Stair guard height in [0.98, 1.12] m, door handle ~1.05 m, skirt bottom -1.80 m
    gh = float(hs['stair_guard_height_m'])
    assert 0.98 <= gh <= 1.12, f'Stair guard height out of [0.98, 1.12]m: {gh:.3f}m'
    dh = float(hs['door_handle_center_above_plinth_m'])
    assert 0.95 <= dh <= 1.15, f'Door handle height out of [0.95, 1.15]m: {dh:.3f}m'
    sk = float(hs['skirt_bottom_z_m'])
    assert -1.82 <= sk <= -1.78, f'Retaining skirt bottom not at -1.80m: {sk:.3f}m'

    # 4. Props audit: primary furniture scale >= 0.94 & pendant lamp clearance/cavity
    props_doc = json.loads(Path(meta['props']).read_text(encoding='utf8'))
    placements = props_doc['placements']
    bank = Path(props_doc['prop_bank'])

    def load_bounds(pid: str):
        pmeta = json.loads((bank / pid / 'source.json').read_text(encoding='utf8'))
        return pmeta.get('bounds_z_up') or pmeta.get('bounds')

    bounds_cache = {}
    min_primary_scale = 999.0
    primary_count = 0
    tables = []
    pendants = []
    for item in placements:
        pid = item['prop']
        sc = float(item['scale'])
        if pid in PRIMARY_FURNITURE_PROPS:
            primary_count += 1
            min_primary_scale = min(min_primary_scale, sc)
            assert sc >= 0.94, f'Primary furniture {pid} @ {item["pos"]} scale={sc:.3f} < 0.94'
        if pid in TABLE_FOOTPRINT_PROPS:
            if pid not in bounds_cache:
                bounds_cache[pid] = load_bounds(pid)
            tables.append((item, bounds_cache[pid]))
        if pid == 'modern_ceiling_lamp_01':
            if pid not in bounds_cache:
                bounds_cache[pid] = load_bounds(pid)
            pendants.append((item, bounds_cache[pid]))

    assert primary_count >= 15, f'Unexpectedly few primary furniture props: {primary_count}'
    assert pendants, 'Expected at least one modern_ceiling_lamp_01 pendant'

    floors_z = sorted([
        float(hs['storey_floors_z']['pavilion_and_tower_l1']),
        float(hs['storey_floors_z']['tower_l2']),
        float(hs['storey_floors_z']['tower_l3']),
    ])

    def over_table(lx: float, ly: float, z_floor: float) -> bool:
        for t_item, tb in tables:
            if abs(float(t_item['pos'][2]) - z_floor) > 0.15:
                continue
            tx, ty = float(t_item['pos'][0]), float(t_item['pos'][1])
            tsc = float(t_item['scale'])
            yaw = math.radians(float(t_item['yaw_deg']))
            c, s = math.cos(-yaw), math.sin(-yaw)
            dx, dy = lx - tx, ly - ty
            rx = (dx * c - dy * s) / tsc
            ry = (dx * s + dy * c) / tsc
            if tb[0][0] <= rx <= tb[1][0] and tb[0][1] <= ry <= tb[1][1]:
                return True
        return False

    pendant_summary = []
    for p_item, pb in pendants:
        sc = float(p_item['scale'])
        assert 0.92 <= sc <= 1.00, f'Pendant scale out of [0.92, 1.00]: {sc:.3f}'
        px, py, pz = [float(v) for v in p_item['pos']]
        below_floors = [fz for fz in floors_z if fz < pz - 1.0]
        assert below_floors, f'No storey floor below pendant {p_item["pos"]}'
        z_floor = max(below_floors)
        above_floors = [fz for fz in floors_z if fz > pz - 0.1]
        z_upper_lim = min(above_floors) if above_floors else float(hi[2])
        bottom_z = pz + float(pb[0][2]) * sc
        top_z = pz + float(pb[1][2]) * sc
        clear_m = bottom_z - z_floor
        is_table = over_table(px, py, z_floor)
        req_clear = 2.05 if is_table else 2.20
        assert clear_m >= req_clear, (
            f'Pendant @ ({px:.2f},{py:.2f},{pz:.2f}) bottom clear={clear_m:.3f}m < {req_clear:.2f}m '
            f'(over_table={is_table})'
        )
        assert top_z < z_upper_lim - 0.05, (
            f'Pendant top {top_z:.3f}m pokes into/above ceiling limit {z_upper_lim:.3f}m'
        )
        pendant_summary.append(f'clear={clear_m:.3f}m(table={is_table},top={top_z:.3f}<{z_upper_lim:.2f})')

    print(f"HUMAN-SCALE PASS: ceilings={ceilings}, risers=({sr['flight_1']:.4f}/{sr['flight_2']:.4f}m, "
          f"max_thresh={max(tr.values()):.3f}m), guard={gh:.2f}m, handle={dh:.2f}m, skirt={sk:.2f}m, "
          f"primary_furniture={primary_count}(min_sc={min_primary_scale:.2f}), "
          f"pendants=[{', '.join(pendant_summary)}]")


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
            if z <= ceiling:
                if z > best:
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


def check_walk(arch: Path):
    col = json.loads((arch / 'collision.json').read_text(encoding='utf8'))
    spec = json.loads((arch / 'walk_spec.json').read_text(encoding='utf8'))
    walk_tris = col['walk_triangles']
    wall_tris = col['wall_triangles']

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
            assert not missing and not hits and max_step <= 0.175, (
                f'Walk check failed on {route["name"]} {direction} (max_step={max_step:.3f}m)'
            )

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
        print(f"BARRIER [{b['name']:22s}]: {'BLOCKED (PASS)' if blocked else 'OPEN (FAIL!)'}")
        assert blocked, f"Barrier not blocked: {b['name']}"
    print('ALL WALKABILITY & BARRIER CHECKS PASSED!')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('arch', type=Path)
    a = p.parse_args()
    arch = a.arch.resolve()
    meta = check_contract(arch)
    check_human_scale(arch, meta)
    check_walk(arch)


if __name__ == '__main__':
    main()
