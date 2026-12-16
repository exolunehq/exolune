"""Audit city garden clearances, planted pockets and page continuity without a GPU.

python tools/city/check_city_gardens.py BANK
"""
import argparse
import json
from pathlib import Path
import struct

from garden_ground import GRID, NATURAL, SCENE, SIDE, digest, np


def audit(bank):
    plan = json.loads((bank / 'layout.json').read_text(encoding='utf-8'))
    library = json.loads((bank / 'library.json').read_text(encoding='utf-8'))
    report = json.loads((bank / 'gardens.json').read_text(encoding='utf-8'))
    source, field = bank / 'scene.bin', bank / 'gardens.bin'
    if (digest(source) != report['scene_sha256'] or report['scene_sha256'] != plan['scene_sha256']
            or library['library_sha256'] != report['library_sha256']
            or report['library_sha256'] != plan['library_sha256']
            or digest(field) != report['gardens_sha256']):
        raise ValueError('Stale city or garden data')
    with source.open('rb') as f:
        _, _, seed, lat, lon, count, nv, ni, x, y, cell, _, walk = SCENE.unpack(f.read(SCENE.size))
    header = struct.Struct('<8s4I3fI2d')
    with field.open('rb') as f:
        info = header.unpack(f.read(header.size))
        directory = np.fromfile(f, '<u4', GRID*GRID).reshape(GRID, GRID)
    pages = report['pages']
    if info != (b'CITYGRD2',GRID,SIDE,pages,count,x,y,cell,seed,lat,lon):
        raise ValueError('Mismatched garden header')
    first = header.size + directory.nbytes
    size = (SIDE+1)**2
    offsets = directory[directory != 0]
    if (field.stat().st_size != first + 4*pages*size or len(offsets) != pages
            or not np.array_equal(offsets, GRID*GRID + np.arange(pages)*size)):
        raise ValueError('Invalid garden page directory')
    data = np.memmap(field,'u1','r',offset=first,shape=(pages,SIDE+1,SIDE+1,4))
    wild = np.broadcast_to(np.array(NATURAL,np.uint8),data.shape[1:])

    def page(i,j):
        if 0 <= i < GRID and 0 <= j < GRID and directory[j,i]:
            return data[(int(directory[j,i])-GRID*GRID)//size]
        return wild

    for j,i in zip(*np.where(directory != 0)):
        a = page(i,j)
        if (not np.array_equal(a[:,0],page(i-1,j)[:,-1]) or not np.array_equal(a[:,-1],page(i+1,j)[:,0])
                or not np.array_equal(a[0],page(i,j-1)[-1]) or not np.array_equal(a[-1],page(i,j+1)[0])):
            raise ValueError(f'Garden discontinuity at page {(i,j)}')

    # Match the shader's bilinear lookup rather than nearest sample tests.
    def sample(points):
        uv = (np.asarray(points)[:,:2]-[x,y])/cell
        inside = np.all((uv >= 0) & (uv < GRID),axis=1)
        result = np.broadcast_to(NATURAL,(len(uv),4)).astype(float)
        i,j = np.floor(uv[inside]).astype(int).T
        words = directory[j,i]
        selected = np.flatnonzero(inside)[words != 0]
        ids = (words[words != 0]-GRID*GRID)//size
        centres = SIDE*(uv[selected] % 1)
        u,v = np.floor(centres).astype(int).T
        a,b = (centres % 1).T[:,:,None]
        result[selected] = ((1-a)*data[ids,v,u]+a*data[ids,v,u+1])*(1-b) + (
            (1-a)*data[ids,v+1,u]+a*data[ids,v+1,u+1])*b
        return result

    base = SCENE.size + 8192 + count*24
    vertices = np.memmap(source,'<f4','r',offset=base,shape=(nv,10))
    faces = np.memmap(source,'<u4','r',offset=base+nv*40,shape=(ni//3,3))[:walk//3]
    slots = [library['material_slots'][k] for k in ('common_paving','path_border','permeable','crop')]
    faces = faces[np.isin(vertices[faces[:,0],8],slots)]
    if not len(faces) or len(faces) != report['paved_triangles']:
        raise ValueError('No matching manufactured surfaces')
    paved = sample(vertices[faces,:2].mean(axis=1))
    if np.any(paved[:,0] >= 4.7):
        raise ValueError('A manufactured triangle admits blades at its centre')
    homes = [obj['position'] for obj in plan['instances'] if library['models'][obj['model']]['kind']
             in ('house','courtyard_habitat','ribbon_habitat')]
    if homes and np.any(sample(homes)[:,0] > 4.7):
        raise ValueError('Unprotected residential footprint')
    segments = [(np.array(a[:2])+np.array(b[:2]))*.5 for line in plan['access_lines']+plan['road_lines']
                for a,b in zip(line,line[1:])]
    if np.any(sample(segments)[:,2:] > 0):
        raise ValueError('A path centre admits woody plants')
    pockets = [np.mean(p[:-1],axis=0) for p in plan.get('garden_islands',[])]
    planted = sample(pockets) if pockets else np.empty((0,4))
    if np.any((planted[:,0] < 4.7) | (planted[:,1] == 0)):
        raise ValueError('Garden pocket centre is covered by paving or unmanaged')
    return dict(pages=pages, paved_triangles=len(faces), residential_centres=len(homes),
                path_segments=len(segments), pockets=len(pockets),
                seeded_beds=int(np.count_nonzero(planted[:,2] > 0)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bank', type=Path)
    print(json.dumps(audit(parser.parse_args().bank), indent=2))
