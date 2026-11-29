"""The lunar spaceport bank: generated sources cooked by the common producer, placed by the reduced plan on moon 1.

docs/spec-ville-procedurale.md#lunar-spaceport. Sources come from `generated_source.py --spec assets/city/lunar-spaceport.json`;
the civil shuttle is the city's, unchanged. The plan: one pressurized street (habitats, the terminal in the middle, straight
tube segments between their collars) on one pad, two landing pads with a shuttle each, a hangar on its own pad. Every
pad is graded into the moon's relief (grading.py), which the engine grades alike (CityGrade.hlsli in AirlessRelief.hlsli).

usage: python tools/city/lunar_spaceport.py --delivery <out> --terrain <moon_probe export .bin> [--cook]
"""
import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, 'E:/ExoluneTools/city-python')
from shapely.geometry import Point  # noqa: E402
from shapely.ops import unary_union  # noqa: E402
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE)]
from layout import Terrain, write_plan  # noqa: E402
from grading import Grading, bank, pad, polygon  # noqa: E402

SPEC = ROOT / 'assets/city/lunar-spaceport.json'
SHUTTLE = 'civil_shuttle'
SEAT_M, MARGIN_M, ROUND_M = .01, 2.5, 3.0
# The reduced plan (plan/plan-reduit-b.png), in the site's metres: the street along +x, entrances towards the pads (-y).
STREET_Y, TERMINAL_X, TUBES_PER_GAP = -90.0, 150.0, 2
LANDING = [(90.0, -380.0), (310.0, -330.0)]
HANGAR = (270.0, -200.0, math.radians(-23))
DECK_FRACTION = .544  # the lunar pad's deck, 2.48 m of its 4.56 m, ray-cast on its source
DECK_RADIUS_M, DECK_SEAT_M = 12.4, .03  # the flat deck inside the blast wall; the raised ground under it
# Tubes enter the airlock collars. Per building: the collar's offset beside the building's axis and the depth of its ring
# face behind the building's end, both ends alike (ray-cast on the delivery-01 sources). The habitat uses its central
# collar, the terminal its collar on the pads' side. A tube end sits PRESS_M past the ring face; neighbouring segments
# overlap TUBE_OVERLAP_M: each end band, its groove and its light strip pass inside the other segment, whose rib
# meets it. At 0.4 m the two grooves still drew a dark slit with a lit line in it.
COLLAR = {'lunar_habitat': (0.0, 1.04), 'lunar_terminal': (-4.58, 1.64)}
PRESS_M, TUBE_OVERLAP_M = .05, 1.16


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cook(delivery, terrain):
    spec = json.loads(SPEC.read_text(encoding='utf8'))
    base = json.loads((ROOT / 'assets/city/solarpunk.json').read_text(encoding='utf8'))
    city = json.loads(Path('G:/ExoluneAssets/city-tripo-2026-11-11/delivery-08/recipe.json').read_text(encoding='utf8'))
    city_sources = json.loads(Path('G:/ExoluneAssets/city-tripo-2026-11-11/delivery-08/bank/production.json').read_text())
    recipe = {k: base[k] for k in ('schema', 'seed', 'authoring', 'lod_ratios', 'source_geometry_budgets', 'detail_contract')}
    recipe.update(name='lunar_spaceport', brief='Reduced lunar spaceport, direction B (steel and armour), moon 1',
                  reference_files=[], assets=[])
    overrides = {}
    for seed, (asset, entry) in enumerate(spec['assets'].items(), start=4001):
        source = delivery / 'models' / asset / 'master.glb'
        meta = json.loads((source.parent / 'source.json').read_text())
        if sha(source) != meta['master_sha256']:
            raise ValueError('Source hash mismatch: ' + asset)
        lo, hi = meta['bounds_z_up']
        # The atlas is read as material classes under the spaceport's rule, as integrate_generated.py does for the city.
        surface = {**spec['surface'], **entry.get('surface', {}), 'floor_z': entry.get('entry', {}).get('z_floor', 0.0)}
        recipe['assets'].append({'id': asset, 'kind': entry['kind'], 'seed': seed, 'width': hi[0] - lo[0], 'depth': hi[1] - lo[1],
                                 'height': hi[2] - lo[2], 'floors': meta['floors'], 'generated_source_sha256': sha(source),
                                 'interiors': [], 'surface': surface})
        overrides[asset] = str(source)
    recipe['assets'].append(next(e for e in city['assets'] if e['id'] == SHUTTLE))
    overrides[SHUTTLE] = next(s['path'] for s in city_sources['sources'] if s['id'] == SHUTTLE)
    (delivery / 'recipe.json').write_text(json.dumps(recipe, indent=2) + '\n', encoding='utf8')
    (delivery / 'overrides.json').write_text(json.dumps(overrides, indent=2) + '\n')
    subprocess.run([sys.executable, str(HERE / 'produce.py'), '--recipe', str(delivery / 'recipe.json'), '--out', str(delivery),
                    '--terrain', str(terrain), '--overrides', str(delivery / 'overrides.json'), '--assets-only'], cwd=ROOT, check=True)


def place(delivery, terrain_path, shuttles=True, deck_ground=False):
    terrain = Terrain(terrain_path)
    bank_dir = delivery / 'bank'
    library = json.loads((bank_dir / 'library.json').read_text())
    models = {m['id']: (i, m) for i, m in enumerate(library['models'])}
    grade = Grading(terrain)
    instances, shapes = [], []

    def size(name):
        lo, hi = models[name][1]['bounds_z_up']
        return np.array(lo), np.array(hi)

    def level(shape):
        """The median natural ground under a footprint, sampled every 2 m."""
        x0, y0, x1, y1 = shape.bounds
        pts = [(x, y) for x in np.arange(x0, x1, 2) for y in np.arange(y0, y1, 2)]
        return float(np.median([terrain.sample(x, y) for x, y in pts if shape.contains(Point(x, y))]))

    def earthwork(cx, cy, yaw, half_a, half_b, round_m=ROUND_M):
        rough = pad(cx, cy, yaw, half_a, half_b, 0, round_m)
        p = pad(cx, cy, yaw, half_a, half_b, level(polygon(rough)), round_m, bank(terrain.slope(cx, cy, max(half_a, half_b))))
        grade.add(p)
        shapes.append(polygon(p))
        return p[7]

    def put(name, x, y, z, yaw, zone):
        instances.append({'model': models[name][0], 'id': name, 'position': [float(x), float(y), float(z)], 'yaw': float(yaw),
                          'tint': 1.0, 'zone': zone})

    # The street: habitats either side of the terminal, tube segments between facing collars on one axis, one level for all.
    lengths = {k: size(k)[1][0] - size(k)[0][0] for k in ('lunar_terminal', 'lunar_habitat', 'lunar_tube')}
    tube = lengths['lunar_tube']
    run = TUBES_PER_GAP * tube - (TUBES_PER_GAP - 1) * TUBE_OVERLAP_M
    order = ['lunar_habitat', 'lunar_habitat', 'lunar_terminal', 'lunar_habitat', 'lunar_habitat']
    # Lay the street out from x = 0: each run leaves one collar and ends in the next one.
    x, centres, starts = 0.0, [], []
    for k, name in enumerate(order):
        if k:
            starts.append(x - COLLAR[order[k - 1]][1] - PRESS_M)
            x = starts[-1] + run - COLLAR[name][1] - PRESS_M
        centres.append(x + lengths[name] / 2)
        x += lengths[name]
    shift = TERMINAL_X - centres[order.index('lunar_terminal')]
    centres, starts = [c + shift for c in centres], [s + shift for s in starts]
    # Each building stands aside so that its collar lies on the street's axis.
    sides = [STREET_Y - COLLAR[name][0] for name in order]
    y0 = min(y + size(n)[0][1] for y, n in zip(sides, order))
    y1 = max(y + size(n)[1][1] for y, n in zip(sides, order))
    street_level = earthwork((centres[0] + centres[-1]) / 2, (y0 + y1) / 2, 0.0,
                             (centres[-1] - centres[0]) / 2 + lengths['lunar_habitat'] / 2 + MARGIN_M, (y1 - y0) / 2 + MARGIN_M)
    for k, name in enumerate(order):
        put(name, centres[k], sides[k], street_level + SEAT_M - size(name)[0][2], 0.0, 'arrival' if name == 'lunar_terminal' else 'core')
    for start in starts:
        for t in range(TUBES_PER_GAP):
            put('lunar_tube', start + tube / 2 + t * (tube - TUBE_OVERLAP_M), STREET_Y,
                street_level + SEAT_M - size('lunar_tube')[0][2], 0.0, 'transport')
    # Landing pads, each with a shuttle on its deck; the hangar on its own pad, its office door towards the pads.
    plo, phi = size('lunar_landing_pad')
    slo, _ = size(SHUTTLE)
    decks = []
    for k, (px, py) in enumerate(LANDING):
        yaw = math.radians(90)  # the rover ramp towards the street
        # A round pad under a round deck: a square one drew a terrace's corners under a grazing Sun.
        half = (phi[0] - plo[0]) / 2 + MARGIN_M
        h = earthwork(px, py, yaw, half, half, half)
        put('lunar_landing_pad', px, py, h + SEAT_M - plo[2], yaw, 'arrival')
        deck = h + SEAT_M + (phi[2] - plo[2]) * DECK_FRACTION
        if shuttles:
            put(SHUTTLE, px, py, deck - slo[2], yaw + (.6 if k else -.4), 'arrival')
        if deck_ground:
            # The engine lands, parks and walks on the relief, not on a mesh: the ground rises under the deck, DECK_SEAT_M
            # below it, and comes back down inside the blast wall around it.
            mesa = pad(px, py, yaw, DECK_RADIUS_M, DECK_RADIUS_M, deck - DECK_SEAT_M, DECK_RADIUS_M, 1.0)
            grade.add(mesa)
            decks.append((px, py, deck))
    hlo, hhi = size('lunar_hangar')
    hx, hy, hyaw = HANGAR
    h = earthwork(hx, hy, hyaw, (hhi[0] - hlo[0]) / 2 + MARGIN_M, (hhi[1] - hlo[1]) / 2 + MARGIN_M)
    put('lunar_hangar', hx, hy, h + SEAT_M - hlo[2], hyaw, 'arrival')
    # No natural object (rock) stands on a pad: the land mask, 256 x 256 cells of 4 m around the anchor.
    cell, side = 4.0, 256
    origin = -side * cell / 2
    bits = np.zeros(side * side // 32, dtype='<u4')
    land = unary_union(shapes).buffer(6)
    for j in range(side):
        for i in range(side):
            if land.contains(Point(origin + (i + .5) * cell, origin + (j + .5) * cell)):
                b = j * side + i
                bits[b // 32] |= np.uint32(1 << (b % 32))
    report = {'instances': instances, 'land_grid': [origin, origin, cell, 1.0], 'foundations': [], 'foundation_materials': {'wall': 0},
              'cables': [], 'road_lines': [], 'access_lines': [], 'transport': {}, 'earthworks': {'pads': [list(p) for p in grade.pads]},
              'parcels': [list(s.exterior.coords) for s in shapes], 'body': json.loads(SPEC.read_text(encoding='utf8'))['body'],
              'art_accepted': False, 'performance_accepted': False}
    # Check: every building and landing pad stands level on its graded pad, as the engine grades it (1 cm seat).
    for p in instances:
        if p['id'] in (SHUTTLE, 'lunar_tube'):
            continue
        lo, hi = size(p['id'])
        c, s = math.cos(p['yaw']), math.sin(p['yaw'])
        base = p['position'][2] + lo[2] - SEAT_M
        for u in (lo[0], 0, hi[0]):
            for v in (lo[1], 0, hi[1]):
                if p['id'] == 'lunar_landing_pad' and ((u and v) or (deck_ground and not u and not v)):
                    continue  # a round deck leaves its bounding box's corners empty; its centre may stand on raised ground
                x, y = p['position'][0] + u * c - v * s, p['position'][1] + u * s + v * c
                if abs(grade.exact(x, y) - base) > .05:
                    raise ValueError(f"{p['id']} not level on its pad at {x:.1f}, {y:.1f}: {grade.exact(x, y) - base:+.2f} m")
    write_plan(bank_dir, report, [], bits, terrain, grade)
    counts = {}
    for p in instances:
        counts[p['id']] = counts.get(p['id'], 0) + 1
    print(json.dumps({'instances': counts, 'pads': len(grade.pads), 'street_level_m': round(street_level, 2),
                      'decks_m': [[round(v, 3) for v in d] for d in decks]}, indent=1))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--delivery', type=Path, required=True)
    p.add_argument('--terrain', type=Path, required=True)
    p.add_argument('--cook', action='store_true')
    p.add_argument('--no-shuttles', action='store_true', help='leave the landing pads free')
    p.add_argument('--deck-ground', action='store_true', help='raise the ground under each deck: a ship lands on it')
    a = p.parse_args()
    if a.cook:
        cook(a.delivery.resolve(), a.terrain.resolve())
    place(a.delivery.resolve(), a.terrain.resolve(), not a.no_shuttles, a.deck_ground)


if __name__ == '__main__':
    main()
