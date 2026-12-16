"""Fitted pedestrian entrances. All geometry is in metres in the city's tangent plane."""
import json
import math
import struct
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points, unary_union


# A terminal's public (+Y) exit is opposite its flight-side gate.
def public_gate(model):
    lo=model['bounds_z_up'][0]
    entry=model.get('entrance_z_up',[0,lo[1],0])
    if model['kind']=='terminal':
        return entry[0],-entry[1]+2.4,1  # public ramp's walking probe in the terminal contract
    return entry[0],entry[1],-1


def width(model):
    return {'house':1.80,'courtyard_habitat':2.05,'ribbon_habitat':2.30,
            'market':2.8,'station':2.9,'terminal':2.9,'civic':2.8,
            'hangar':2.5,'greenhouse':2.2}.get(model['kind'],2.0)


def section(t,x,y,sign):
    """First tread or ramp along the incoming line. Stop above the earthwork's cover."""
    a=t.reshape((-1,3))
    b=np.roll(t,-1,axis=1).reshape((-1,3))
    ok=(a[:,0]<=x)!=(b[:,0]<=x)
    a=a[ok];b=b[ok]
    q=(a+(b-a)*((x-a[:,0])/(b[:,0]-a[:,0]))[:,None])[:,1:].reshape(-1,2,2)
    q[:,:,0]=(q[:,:,0]-y)*sign
    p,r=q[:,0],q[:,1]
    result=q[(q[:,:,1]>=.066)&(q[:,:,1]<=.19)].tolist()
    sel=(p[:,1]-.066)*(r[:,1]-.066)<0
    run=(r[sel,0]-p[sel,0])/(r[sel,1]-p[sel,1])
    result.extend([[z,.066] for z in p[sel,0]+run*(.066-p[sel,1])])
    return max(((d,h) for d,h in result if -2<d<6),default=(0,.14))


def load_library(file):
    """Read thresholds from the same LOD0 opaque geometry used by the game. Keep source JSON immutable."""
    file=Path(file)
    library=json.loads(file.read_text(encoding='utf8'))
    binary=file.with_suffix('.bin')
    if not binary.exists():return library
    with binary.open('rb') as f:
        magic,version,nmodel,nmat,nv,ni=struct.unpack('<8s5I',f.read(28))
    if magic!=b'CITYLIB1' or version!=5:return library
    if nmodel!=len(library['models']):raise ValueError('City model list differs from cooked library')
    vertex_start=binary.stat().st_size-ni*4-nv*48
    vertices=np.memmap(binary,mode='r',dtype='<f4',offset=vertex_start,shape=(nv,12))
    indices=np.memmap(binary,mode='r',dtype='<u4',offset=vertex_start+nv*48,shape=(ni,))
    for model in library['models']:
        if not model.get('entrance_z_up'):continue
        lod=model['levels'][0];first=lod['first_index']
        t=vertices[indices[first:first+lod['indices']].reshape(-1,3),:3].astype(float)
        # Exclude seams, light bars, walls, and the next step up.
        normal=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
        t=t[(abs(normal[:,2])>.94*np.linalg.norm(normal,axis=1))&
            (abs(normal[:,2])>.06)&(t[:,:,2].max(axis=1)>.065)&(t[:,:,2].min(axis=1)<.20)]
        x,y,sign=public_gate(model)
        half=width(model)*.5
        model['_lip']=[(float(side),*section(t,x+side,y,sign)) for side in np.linspace(-half,half,13)]
    return library


def approach(model,x,y,yaw,network,body,blocked,seat,terminal=False):
    """Leave perpendicular to the entrance. Only turn once the full lane clears the facade."""
    gx,gy,sign=public_gate(model)
    c,s=math.cos(yaw),math.sin(yaw)
    gate=np.array([x+c*gx-s*gy,y+s*gx+c*gy])
    out=sign*np.array([-s,c]);side=np.array([c,s])
    half=width(model)*.5
    contour=model.get('_lip',[(-half,0,.14),(half,0,.14)])
    # The walkable marker may be on the second step. Clip the apron independently to the
    # actual lip and tuck the last 6 cm just underneath the tread. Keep the walking line.
    nose=[gate+u*side+(depth-.06)*out for u,depth,_ in contour]
    lead=max((a-gate)@out for a in nose)
    edge=model['bounds_z_up'][int(sign>0)][1]
    pivot=gate+max(lead+2.35,sign*(edge-gy)+half+1.15)*out
    end=np.array(nearest_points(Point(pivot),network)[1].coords[0])
    options=[[pivot,end]]
    # Wrap a rear-facing exit around a clear side of the building. At an airport
    # follow the front of the concourse before turning toward its public square.
    for u in (-1,1):
        inset=model['bounds_z_up'][int(u>0)][0]-gx+u*(half+1.40)
        corner=pivot+inset*side
        target=np.array(nearest_points(Point(corner),network)[1].coords[0])
        options.append([pivot,corner,target])
        far=gate+inset*side+min((target-gate)@out,0)*out
        options.append([pivot,corner,far,np.array(nearest_points(Point(far),network)[1].coords[0])])
    # Give a public door an off-axis shoulder for waiting, keeping the clear route down the middle.
    apron=Polygon([*nose,pivot+side*half,pivot-side*half])
    if model['kind'] in {'station','terminal','market','civic'}:
        spread=half+(.95 if terminal else .70)
        mid=(nose[len(nose)//2]+pivot)*.5
        landing=Polygon([*nose,mid+side*spread,pivot+side*half,pivot-side*half,mid-side*spread])
        if landing.is_valid and not blocked(landing):apron=landing
    if not apron.is_valid or blocked(apron):return None
    mouth=LineString(nose)
    choices=[]
    for points in options:
        tail=LineString(points)
        if tail.length<=1e-4 or tail.length>(155 if terminal else 105):continue
        line=LineString([gate,*points])
        if not line.is_simple or (not terminal and line.length>=105):continue
        if tail.distance(body)<=half or tail.distance(mouth)<half+.38:continue
        path=apron.union(tail.buffer(half,quad_segs=5))
        if path.geom_type!='Polygon' or path.interiors or blocked(path):continue
        choices.append((line.length,line,path))
        if len(points)==2:break
    if not choices:return None
    length,line,path=min(choices,key=lambda q:q[0])
    meta={'width':half*2,'mouth':[list(p) for p in nose],'normal':list(out),
          'lift':float(np.median([h for _,_,h in contour]))+seat-.014,'usage':model['kind']}
    return line,path,meta


def raised_level(base,docks):
    """Blend the final approach to the tread, including low ramps. No change to natural relief."""
    bins={}
    for dock in docks:
        nx,ny=dock['normal'];line=dock['mouth']
        x,y=line[len(line)//2]
        for ix in range(math.floor((x-6)/8),math.floor((x+6)/8)+1):
            for iy in range(math.floor((y-6)/8),math.floor((y+6)/8)+1):
                bins.setdefault((ix,iy),[]).append((x,y,nx,ny,dock['width']*.5,dock['lift']))
    def level(x,y):
        h=base(x,y)
        for cx,cy,nx,ny,half,lift in bins.get((math.floor(x/8),math.floor(y/8)),()):
            dx,dy=x-cx,y-cy
            d=max(0.,abs(dx*nx+dy*ny)-.65,abs(dx*ny-dy*nx)-half)
            if d<2.1:
                t=d/2.1
                h+=(lift-.15)*(1-t*t*(3-2*t))
        return h
    return level


def partitions(whole,commons,docks):
    """Only exposed sides carry a curb. Remove transverse returns after the pavement union."""
    mouths=[LineString(d['mouth']) for d in docks]
    openings=unary_union([m.buffer(.84,quad_segs=5) for m in mouths])
    border=whole.difference(whole.buffer(-.18,quad_segs=4)).difference(openings)
    inner=whole.difference(border)
    public={'civic','market','station','terminal','hangar'}
    thresholds=[m.buffer(3.35 if d['usage'] in public else 1.15,quad_segs=6)
                for m,d in zip(mouths,docks)]
    paving=inner.intersection(unary_union([commons.buffer(.65),*thresholds]))
    return inner.difference(paving),paving,border
