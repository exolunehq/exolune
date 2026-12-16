"""Verify the fitted approaches in a cooked city. No engine or performance sampling."""
import argparse
import hashlib
import json
import math
import struct
from collections import Counter
from pathlib import Path

import numpy as np
from layout import LineString, Point, Polygon, unary_union
import shapely


def wall_sections(file, library, height=1.4):
    """Section the static collision walls in each model frame, leaving operable doors open."""
    sections={}
    with file.open('rb') as f:
        magic,version,count,*_=struct.unpack('<8s5I',f.read(28))
        if (magic,version,count)!=(b'CITYLIB1',5,len(library['models'])):
            raise ValueError('Expected the matching CITYLIB1 v5 model list')
        for model in library['models']:
            key=f.read(64).split(b'\0')[0].decode()
            if key!=model['id']:raise ValueError('Model identifiers differ')
            levels=struct.unpack('<6fI',f.read(28))[-1]
            f.seek(levels*16,1)
            floors,walls=struct.unpack('<2I',f.read(8))
            f.seek(floors*36,1)
            t=np.frombuffer(f.read(walls*36),dtype='<f4').reshape(-1,3,3).astype(float)
            props=struct.unpack('<I',f.read(4))[0]
            f.seek(props*36,1)
            if not walls:continue
            # Every straddling triangle contributes exactly two edge intersections.
            low=t[:,:,2]<height
            selected=low!=np.roll(low,1,axis=1)
            a=t[selected];b=np.roll(t,1,axis=1)[selected]
            alpha=(height-a[:,2:3])/(b[:,2:3]-a[:,2:3])
            edges=(a[:,:2]+alpha*(b[:,:2]-a[:,:2])).reshape(-1,2,2)
            sections[key]=shapely.linestrings(edges)
    return sections


def paving(file,library):
    """Index the actual walkable surfaces, not the planning polygons."""
    with file.open('rb') as f:
        header=struct.unpack('<8s2I2d3I4fI',f.read(64))
    if header[:2]!=(b'CITYSCN1',4):raise ValueError('Expected CITYSCN1 v4')
    count,nv,ni=header[5:8]
    start=64+8192+24*count
    v=np.memmap(file,'<f4','r',offset=start,shape=(nv,10))
    i=np.memmap(file,'<u4','r',offset=start+40*nv,shape=(ni//3,3))[:header[-1]//3]
    return v,i


def indices(v,i,library):
    slots=library['material_slots']
    def index(names):
        ids=[slots[name] for name in names]
        faces=i[np.isin(v[i[:,0],8],ids)]
        return shapely.STRtree(shapely.polygons(v[faces,:2]))
    return index(['path_border']),index(['permeable','common_paving'])


def terminal_route(bank,plan,v,i):
    """Continue the real terminal walk across its whole branch and onto the receiving lane."""
    owner=next(p for p in plan['instances'] if 'landside' in p)
    name=owner['id']
    path=next(q for q in plan['access_lines'] if q[0]==owner['landside'])
    final=Point(path[-1])
    road=min((LineString(r) for r in plan['road_lines']),key=lambda r:r.distance(final))
    station=road.project(final)
    path=path+[list(road.interpolate(station-1.6 if station>1.6 else station+1.6).coords[0])]
    faces=np.array(v[i,:3],dtype=float)
    tree=shapely.STRtree(shapely.polygons(faces[:,:,:2]))
    x0,y0,z0=owner['position']
    c,s=math.cos(owner['yaw']),math.sin(owner['yaw'])
    def local(q):
        x,y=q[0]-x0,q[1]-y0
        return [round(x*c+y*s,4),round(-x*s+y*c,4)]
    overrides=json.loads((bank/'overrides.json').read_text(encoding='utf8'))
    source=Path(overrides[name]).parent/'walk_spec.json'
    spec=json.loads(source.read_text(encoding='utf8'))
    route=next(r for r in spec['routes'] if math.dist(r['points'][-1][:2],local(path[0]))<.1)
    route['name']+='_to_square'
    for a,b in zip(path,path[1:]):
        leg=LineString([a,b])
        n=math.ceil(leg.length/2.5)
        for j in range(1,n+1):
            p=leg.interpolate(j/n,normalized=True)
            levels=[]
            for k in tree.query(p,predicate='intersects'):
                t=faces[k]
                weights=np.linalg.solve(np.vstack((t[:,:2].T,np.ones(3))),[p.x,p.y,1])
                levels.append(float(weights@t[:,2]))
            if not levels:raise ValueError(f'No pavement on terminal route at {p}')
            route['points'].append([*local(p.coords[0]),round(max(levels)-z0,4)])
    return {name:spec}


def check(bank,terminal=None):
    plan=json.loads((bank/'layout.json').read_text(encoding='utf8'))
    library=json.loads((bank/'library.json').read_text(encoding='utf8'))
    for kind,filename in [('planner','layout.py'),('composition','settlement.py'),
                          ('masterplan','masterplan.py'),('thresholds','thresholds.py')]:
        if hashlib.sha256(Path(__file__).with_name(filename).read_bytes()).hexdigest()!=plan[kind+'_sha256']:
            raise ValueError(f'{filename} differs from the plan')
    for kind in ('library','scene'):
        with (bank/(kind+'.bin')).open('rb') as binary:
            actual=hashlib.file_digest(binary,'sha256').hexdigest()
        if actual!=plan[kind+'_sha256']:raise ValueError(f'{kind}.bin differs from the plan')
    walls=wall_sections(bank/'library.bin',library)
    vertices,faces=paving(bank/'scene.bin',library)
    kerb,walk=indices(vertices,faces,library)
    islands=unary_union([Polygon(outline) for outline in plan['garden_islands']])
    network=unary_union([LineString(q) for q in plan['road_lines']])
    rises=shapely.STRtree([Polygon(s['outline']) for s in plan['foundations'] if s['kind']=='stair'])
    owners={tuple(i.get('landside',i['entrance'])):i for i in plan['instances'] if 'entrance' in i}
    failed=[]; tested=0;counts=Counter()
    if islands.intersects(network):failed.append('Garden obstructs a shared route')
    for index,(points,entry) in enumerate(zip(plan['access_lines'],plan['access_docks'],strict=True)):
        owner=owners[tuple(points[0])]
        name=owner['id'];counts[name]+=1
        line=LineString(points)
        def reject(message):failed.append(f'{index} {name} {message}')
        junction=Point(points[-1])
        if junction.distance(network)>1e-4:reject('Disconnected path')
        if not len(walk.query(junction,predicate='intersects')):reject('Path ends on bare soil')
        if len(rises.query(junction.buffer(.6),predicate='intersects')):reject('Tread at crossing')
        if line.intersects(islands):reject('Garden on access')
        if name in walls:
            tested+=1
            c,s=math.cos(owner['yaw']),math.sin(owner['yaw'])
            local=(np.array(points)-owner['position'][:2])@np.array([[c,-s],[s,c]])
            if shapely.intersects(walls[name],LineString(local)).any():reject('Own wall cuts approach')
        mouth=LineString(entry['mouth'])
        if len(kerb.query(mouth.buffer(.3),predicate='intersects')):reject('Curb at entry')
        for frac in (.2,.5,.8):
            p=np.array(mouth.interpolate(frac,normalized=True).coords[0])+.18*np.array(entry['normal'])
            if not len(walk.query(Point(p),predicate='intersects')):reject('Missing paving at landing')
    benches={np.argmin([math.dist(i['position'][:2],m['centre'])for m in plan['districts']])
             for i in plan['instances'] if i['id'] in ('planted_bench','planted_bench_wild') and i.get('seat')=='paving'}
    if terminal and not failed:
        terminal.write_text(json.dumps(terminal_route(bank,plan,vertices,faces),indent=2)+'\n',encoding='utf8')
    return {'passed':not failed,'errors':failed,'seed':plan['seed'],'scene_sha256':plan['scene_sha256'],
            'layout_sha256':hashlib.sha256((bank/'layout.json').read_bytes()).hexdigest(),
            'library_sha256':plan['library_sha256'],'entrances':sum(counts.values()),'by_model':dict(counts),
            'static_wall_sections_1_4m':tested,'planted_islands':len(plan['garden_islands']),
            'islands_m2':round(islands.area,2),'furnished_courts':len(benches)}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bank',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--terminal-walk',type=Path,help='Write a check_batch_walk.py --manifest for the port')
    args=parser.parse_args()
    result=check(args.bank,args.terminal_walk)
    text=json.dumps(result,indent=2)
    if args.out:args.out.write_text(text+'\n',encoding='utf8')
    print(text)
    raise SystemExit(0 if result['passed'] else 1)
