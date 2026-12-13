"""Local pre-handoff contract & 3-storey walkability verifier for `shell_tall`.

Checks:
  1. source.json schema, SHA-256 integrity of master.glb, collision.json, props.json,
     lightmap_furnished.png, maison.blend, tripo_source, and all listed tools/city/*.py scripts.
  2. Exact CPU walkability along walk_spec.json routes (mirroring City::BuildingSurface
     and City::ResolveMovement with r=0.28 m, body Z=[z+0.35, z+1.68], maxStep=0.30 m)
     and verifies every declared barrier is blocked.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
D03_DRAFT_SHA = '113ad5c4d31326bb6a0a40997cd469c31c04b61632f2e5fa63673af8995ce850'


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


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
    print(f"CONTRACT PASS: id={meta['id']}, tris={meta['triangles']}, "
          f"pv_fields={len(meta['roof_laminate']['fields'])}, "
          f"props={fc['placements']}, uv1_conflicts=0, all {len(meta['tools'])} tool hashes verified!")
    return meta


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
            assert not missing and not hits and max_step <= 0.195, f'Walk check failed on {route["name"]} {direction}'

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
    check_contract(a.arch.resolve())
    check_walk(a.arch.resolve())


if __name__ == '__main__':
    main()
