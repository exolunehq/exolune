"""Resolve manufactured clearances and planted beds on an already cooked Exolune city.

Run after the final layout: python tools/city/garden_ground.py <bank>.
The optional CITYGRD2 sidecar is independent of the legacy land grid and lunar banks.
No height samples are stored: every blade, stone and shrub uses Exolune's graded terrain.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path.append('E:/ExoluneTools/city-python')
import cv2
import numpy as np


GRID = 256
SIDE = 32
N = GRID * SIDE
SCENE = struct.Struct('<8s2I2d3I4fI')
# Sparse 32 by 32 sample cells, with one extra row and column shared with the next
# page for continuous bilinear filtering. The shader decodes four bytes per node.
NATURAL = [255, 0, 0, 255]


def digest(file):
    with file.open('rb') as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def smooth(low, high, values):
    t = np.clip((values-low) / (high-low), 0, 1)
    return t*t*(3-2*t)


def generate(bank):
    plan = json.loads((bank/'layout.json').read_text(encoding='utf-8'))
    library = json.loads((bank/'library.json').read_text(encoding='utf-8'))
    scene = bank/'scene.bin'
    with scene.open('rb') as stream:
        magic, version, seed, lat, lon, count, nv, ni, x, y, cell, _, walk = SCENE.unpack(stream.read(SCENE.size))
    if (magic, version) != (b'CITYSCN1', 4) or count != len(plan['instances']) or walk > ni:
        raise ValueError('Expected a complete Exolune CITYSCN1 v4 scene')
    if digest(scene) != plan['scene_sha256'] or library['library_sha256'] != plan['library_sha256']:
        raise ValueError('layout.json does not match the scene or library')
    if not plan.get('districts') or not plan.get('commons'):
        raise ValueError('Expected a pedestrian settlement plan')
    pitch = cell / SIDE
    origin = np.array([x, y])
    def grid(points):
        return np.rint((np.asarray(points)[:, :2]-origin) / pitch).astype(np.int32)
    def fill(layer, outline):
        cv2.fillPoly(layer, [grid(outline)], 0)
    def line(layer, path, width):
        cv2.polylines(layer, [grid(path)], False, 0, max(1, round(width/pitch)))


    # Take the actual paved triangles after path union, including access flares,
    # islands, curbs, stairs and crops. Painting axes alone would miss their width.
    hard = np.ones((N+1, N+1), np.uint8)

    offset = SCENE.size + 8192 + count*24
    vertices = np.memmap(scene, '<f4', mode='r', offset=offset, shape=(nv, 10))
    triangles = np.memmap(scene, '<u4', mode='r', offset=offset + nv*40, shape=(ni//3, 3))
    slots = library['material_slots']
    top = triangles[:walk//3]
    ground_ids = [slots[k] for k in ('common_paving','path_border','permeable','crop')]
    top = top[np.isin(vertices[top[:,0],8], ground_ids)]
    for triangle in grid(vertices)[top]:
        cv2.fillConvexPoly(hard, triangle, 0)

    # Model outline and placement transforms are shared with the cooker. Never
    # cut a rectangular lawn to match the rectangular earthworks under a house.
    wood = np.ones_like(hard)
    bed = wood.copy()
    for obj in plan['instances']:
        model = library['models'][obj['model']]
        if model['kind'] in ('suspended_train', 'guideway', 'cable_cabin', 'shuttle'):
            continue
        lo, hi = model['bounds_z_up']
        boundary = model.get('footprint_outline') or [(lo[0],lo[1]),(lo[0],hi[1]),(hi[0],hi[1]),(hi[0],lo[1])]
        c, s = np.cos(obj['yaw']), np.sin(obj['yaw'])
        poly = np.array(boundary)[:, :2] @ [[c,s],[-s,c]] + obj['position'][:2]
        fill(hard, poly)
        if model['kind'] in ('house','courtyard_habitat','ribbon_habitat','market','civic','station'):
            fill(wood, poly)
        if model['kind'] in ('planter','bench'):
            fill(bed, poly)
    # Reserve actual approaches and unmown links for walking. Also protect the
    # farm structures, the landing area and transport routes from woody growth.
    for a,b,_ in plan.get('pier_members', []):
        # Only the footing is a hard exclusion. Beams overhead still allow grass.
        if a[:2] == b[:2]:
            line(hard, [a,b], 2.0)
    hard = np.packbits(hard, axis=1)
    route = np.ones_like(wood)
    for path in plan['road_lines']:
        line(route, path, 3.2)
    for path in plan['access_lines']:
        line(route, path, 2.4)
    for p in plan.get('garden_islands', []):
        fill(bed, p)
    bed = np.packbits(bed, axis=1)
    for cable in plan['cables']:
        line(wood, cable, 24)
    if plan['transport'].get('guideway_elevation_m') is not None:
        line(wood, plan['masterplan']['rail'], 32)
    for a,b,c,d in (plan['transport'].get('corridor') or {}).get('segments', []):
        line(wood, [(a,b),(c,d)], 32)
    port = plan['earthworks'].get('spaceport')
    if port:
        px, py, c, s, w, h = port[:6]
        poly = np.array([[-w,-h],[w,-h],[w,h],[-w,h]]) @ [[c,s],[-s,c]] + [px,py]
        fill(route, poly)
        fill(wood, poly)
    wood = np.packbits(wood, axis=1)
    route = np.packbits(route, axis=1)
    habitat = np.ones((N+1,N+1), np.uint8)
    for path in plan['masterplan'].get('habitat_corridors', []):
        line(habitat, path, 2*plan['masterplan']['corridor_half_width_m'])

    habitat = np.packbits(habitat,axis=1)

    # Work in horizontal strips. Include every neighbour within the largest
    # stored distance (25.5 m) plus the mask radius on both sides. The strip's
    # trailing row reappears as the first row of the next set of pages.
    halo = int(np.ceil(25.5/pitch)) + 4
    edge_x = np.minimum(np.arange(N+1),N-np.arange(N+1)).astype(np.float32)[None,:]
    xx = (np.arange(N+1, dtype=np.float32)*pitch + x)[None,:]
    def strip(first,last):
        start, stop = max(0,first-halo), min(N+1,last+halo)
        def distance(bits):
            raw = np.unpackbits(bits[start:stop], axis=1, count=N+1)
            values = cv2.distanceTransform(raw, cv2.DIST_L2, cv2.DIST_MASK_5)
            return values[first-start:last-start] * pitch
        field = np.empty((last-first,N+1,4), np.uint8)
        # A strip with no painted feature returns the largest float in
        # OpenCV. Clamp before converting to decimetres.
        field[:,:,0] = np.rint(np.minimum(distance(hard),25.5)*10)
        clear = field[:,:,0].astype(np.float32)*.1
        tree = distance(wood)
        flow = distance(route)
        pocket = distance(bed)
        corridor = distance(habitat)
        yy = (np.arange(first,last,dtype=np.float32)*pitch + y)[:,None]
        # A continuous modulation fixed to the city replaces independently
        # thinned grid cells. A path verge becomes a lawn then a native meadow.
        bend = np.sin(.23*xx + .17*yy) + .62*np.sin(.32*yy - .07*xx) + .31*np.sin(.73*xx + .64*yy)
        tend = (1-smooth(5,20,clear+2.25*bend))*smooth(0,4,corridor)
        verge = 1-smooth(1.7,4.0,flow)
        mixed = smooth(.48,1.56,bend) * smooth(1.4,4,clear)
        accent = 1-smooth(.2,2.1,pocket)
        beds = np.maximum(mixed,accent) * (1-verge) * tend * smooth(.48,1.18,clear)
        canopy = smooth(3.5,9,clear)*smooth(8,15,tree)*(1-.82*tend)*(1-verge)
        field[:,:,1] = np.rint(255*np.maximum(tend,verge))
        field[:,:,2] = np.rint(255*beds)
        field[:,:,3] = np.rint(255*canopy)

        # Where a branch of the railway exits the bank, let CityCorridor
        # continue the exclusion beyond the field. Its outermost samples must
        # meet the wild sentinel exactly, including the tree channel.
        rows = np.arange(first,last,dtype=np.float32)[:,None]
        edge = smooth(0,12,np.minimum(edge_x,np.minimum(rows,N-rows))*pitch)
        for channel,wild in enumerate(NATURAL):
            field[:,:,channel] = np.rint(wild*(1-edge)+field[:,:,channel]*edge)
        return field

    # Stream only active pages behind a reserved index. Neither the 8k RGBA
    # field nor the five 8k float distance maps need to be resident at once.
    index = np.zeros((GRID,GRID), '<u4')
    target = bank/'gardens.bin'
    pages = 0
    header = struct.Struct('<8s4I3fI2d')
    with target.with_suffix('.tmp').open('wb') as stream:
        stream.seek(header.size + index.nbytes)
        for base in range(0,GRID,4):
            field = strip(base*SIDE, (base+4)*SIDE+1)
            active = np.any(field != np.array(NATURAL, np.uint8), axis=2)
            for row in range(4):
                sl = slice(row*SIDE, (row+1)*SIDE+1)
                used = active[sl].any(axis=0)
                for col in range(GRID):
                    sc = slice(col*SIDE,(col+1)*SIDE+1)
                    if used[sc].any():
                        index[base+row,col] = GRID*GRID + pages*(SIDE+1)**2
                        stream.write(field[sl,sc].tobytes())
                        pages += 1
        stream.seek(0)
        stream.write(header.pack(b'CITYGRD2',GRID,SIDE,pages,count,x,y,cell,seed,lat,lon))
        stream.write(index.tobytes())
    target.with_suffix('.tmp').replace(target)
    meta = dict(scene_sha256=plan['scene_sha256'],library_sha256=plan['library_sha256'],
                generator_sha256=digest(Path(__file__)), gardens_sha256=digest(target),
                pitch_m=pitch, pages=pages, bytes=target.stat().st_size,
                paved_triangles=len(top),garden_islands=len(plan.get('garden_islands', [])))
    (bank/'gardens.json').write_text(json.dumps(meta,indent=2)+'\n', encoding='utf-8')
    return meta


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    print(json.dumps(generate(parser.parse_args().bank), indent=2))
