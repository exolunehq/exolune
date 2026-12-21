"""Shared garden habitats and manufactured paths on Exolune's own relief.

No imported city layout and no replacement terrain. Shapely performs polygon
unions so intersections share one road surface instead of overlapping ribbons.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import random
import struct
import sys
import numpy as np
sys.path.insert(0,'E:/ExoluneTools/city-python')
from shapely.geometry import Point,Polygon,LineString,box
from shapely.ops import unary_union,nearest_points
from shapely import constrained_delaunay_triangles
from shapely.affinity import rotate,translate


class Terrain:
    def __init__(self,path):
        self.path=Path(path).resolve()
        data=Path(path).read_bytes()
        magic,self.side,self.seed,self.lat,self.lon,self.cell=struct.unpack_from('<8s2I3d',data)
        if magic!=b'CITYGRD1' or len(data)!=40+self.side*self.side*4:raise ValueError('Invalid terrain export')
        self.values=np.frombuffer(data,dtype='<f4',offset=40).reshape(self.side,self.side)
        if not np.isfinite(self.values).all():raise ValueError('Nonfinite terrain')
        self.digest=hashlib.sha256(data).hexdigest();self.half=(self.side//2)*self.cell
        # The sea lies below 2 m. Until the engine exports its rivers, a site may state its
        # river surface in `<export>.json`; the planner keeps clear of both by `margin`.
        sidecar=self.path.with_name(self.path.name+'.json')
        self.meta=json.loads(sidecar.read_text(encoding='utf8')) if sidecar.exists() else {}
        self.water_level=max(2.0,float(self.meta.get('water_level_m',2.0)))
        self.wet_masks={}
        # A wider, coarser export of the same anchor carries what reaches beyond the site: the guideway's branches.
        self.region=None
        if self.meta.get('regional_export'):
            region=Terrain(self.meta['regional_export'])
            if (region.lat,region.lon,region.seed)!=(self.lat,self.lon,self.seed):raise ValueError('Regional export does not share the site anchor')
            self.region=region

    def wet(self,x,y,margin=10.0):
        """Water, or land within `margin` metres of water, at (x, y)."""
        if self.wet_masks.get('values') is not self.values:self.wet_masks={'values':self.values}
        mask=self.wet_masks.get(margin)
        if mask is None:
            mask=self.values<self.water_level
            for _ in range(int(math.ceil(margin/self.cell))):
                p=np.pad(mask,1);mask=np.logical_or.reduce([p[1+dy:1+dy+self.side,1+dx:1+dx+self.side] for dy in (-1,0,1) for dx in (-1,0,1)])
            self.wet_masks[margin]=mask
        ix=int(round(x/self.cell+self.side//2));iy=int(round(y/self.cell+self.side//2))
        if not 0<=ix<self.side or not 0<=iy<self.side:return True
        return bool(mask[iy,ix])

    def slope(self,x,y,radius):
        """Median ground slope (rise over run) within `radius` metres of (x, y)."""
        r=max(1,int(radius/self.cell));ix=int(x/self.cell+self.side//2);iy=int(y/self.cell+self.side//2)
        patch=self.values[max(0,iy-r):iy+r+1,max(0,ix-r):ix+r+1].astype('f8')
        if patch.shape[0]<3 or patch.shape[1]<3:return 1.0
        gy,gx=np.gradient(patch,self.cell);return float(np.median(np.hypot(gx,gy)))

    def height(self,x,y):
        """The ground at (x, y): the site's export, then the regional one around it; None beyond both."""
        for terrain in (self,self.region):
            if terrain is None:continue
            try:return terrain.sample(x,y)
            except ValueError:continue
        return None

    def sample(self,x,y):
        gx=x/self.cell+self.side//2;gy=y/self.cell+self.side//2
        ix=int(math.floor(gx));iy=int(math.floor(gy))
        if not 0<=ix<self.side-1 or not 0<=iy<self.side-1:raise ValueError('City exceeds sampled terrain')
        u=gx-ix;v=gy-iy;a,b=self.values[iy,ix:ix+2];c,d=self.values[iy+1,ix:ix+2]
        return float((a+(b-a)*u)*(1-v)+(c+(d-c)*u)*v)


def footprint(model,x,y,yaw,margin=1.2):
    lo,hi=model['bounds_z_up']
    shape=box(lo[0]-margin,lo[1]-margin,hi[0]+margin,hi[1]+margin)
    return translate(rotate(shape,math.degrees(yaw),origin=(0,0)),x,y)


def support(terrain,shape):
    x0,y0,x1,y1=shape.bounds
    heights=[]
    for y in np.linspace(y0,y1,max(3,math.ceil((y1-y0)/3))):
        for x in np.linspace(x0,x1,max(3,math.ceil((x1-x0)/3))):
            if shape.covers(Point(x,y)):heights.append(terrain.sample(x,y))
    for x,y in shape.exterior.coords:heights.append(terrain.sample(x,y))
    return min(heights),max(heights)


def build_plan(terrain,library,seed):
    from settlement import compose
    return compose(terrain,library,seed)


# Built paths (docs/spec-ville-procedurale.md#ground-and-access): level across, PATH_LIFT above the highest graded
# ground across them, so the relief never shows through; a CURB_M stone curb along every edge; a SKIRT_M stone side
# down into the ground, so a path reads as a built course with its own thickness, not a strip laid on the slope.
PATH_LIFT,CURB_M,SKIRT_M=.15,.06,.75
_RING8=tuple((math.cos(k*math.tau/8),math.sin(k*math.tau/8)) for k in range(8))


def exact_sampler(terrain,grade=None):
    """Fast scalar evaluator matching CityGrade.hlsli / City::Grade exactly when `grade` is provided."""
    if grade is None or not getattr(grade,'pads',None):
        return terrain.sample
    from grading import KNEE,ROUND,CELLS
    origin=(-terrain.half,-terrain.half);gcell=terrain.half*2/CELLS
    cells,flat=grade.index(origin,gcell)
    pads=grade.pads;reaches=grade.reach
    # Precompute tight AABB per pad so scalar lookup skips distant pads in the same 32x32 cell.
    pad_items=[]
    for (cx,cy,c,s,a,b,r,lv,talus),reach in zip(pads,reaches):
        ex=abs(a*c)+abs(b*s)+reach;ey=abs(a*s)+abs(b*c)+reach
        pad_items.append((cx-ex,cy-ey,cx+ex,cy+ey,cx,cy,c,s,a,b,r,lv,talus))
    cell_pads=[tuple(pad_items[k] for k in flat[(c&0xffff):(c&0xffff)+(c>>16)]) for c in cells]
    nat=grade.natural.tolist();side=terrain.side;half=side//2;tcell=terrain.cell;inv_tcell=1.0/tcell
    ox,oy=origin;inv_gcell=1.0/gcell;inv_2rnd=0.5/ROUND;half_rnd=0.5*ROUND;knee=KNEE;rnd=ROUND
    cache={}
    def sample(x,y):
        key=(int(x*1000.0),int(y*1000.0))
        hit=cache.get(key)
        if hit is not None:return hit
        gx=x*inv_tcell+half;gy=y*inv_tcell+half
        i=int(gx) if gx>=0.0 else int(math.floor(gx))
        j=int(gy) if gy>=0.0 else int(math.floor(gy))
        if i<0:i=0
        elif i>side-2:i=side-2
        if j<0:j=0
        elif j>side-2:j=side-2
        u=gx-i;v=gy-j
        r0=nat[j];r1=nat[j+1]
        h=(r0[i]*(1.0-u)+r0[i+1]*u)*(1.0-v)+(r1[i]*(1.0-u)+r1[i+1]*u)*v
        ix=int((x-ox)*inv_gcell);iy=int((y-oy)*inv_gcell)
        if 0<=ix<CELLS and 0<=iy<CELLS:
            for x0,y0,x1,y1,cx,cy,c,s,a,b,r,lv,talus in cell_pads[iy*CELLS+ix]:
                if x<x0 or x>x1 or y<y0 or y>y1:continue
                dx=x-cx;dy=y-cy
                qx=dx*c+dy*s;qy=-dx*s+dy*c
                ex=abs(qx)-a+r;ey=abs(qy)-b+r
                mx=ex if ex>0.0 else 0.0;my=ey if ey>0.0 else 0.0
                mxy=ex if ex>ey else ey
                dist=math.hypot(mx,my)+(mxy if mxy<0.0 else 0.0)-r
                if dist<=0.0:
                    h=lv;continue
                limit=talus*(dist*dist*inv_2rnd if dist<rnd else dist-half_rnd)
                w=knee if knee<limit else limit
                dv=h-lv;ad=-dv if dv<0.0 else dv
                if ad>=limit+w:
                    h=lv+(limit if dv>=0.0 else -limit)
                elif ad>limit-w:
                    t_=ad-(limit-w)
                    clamped=(limit-w)+t_-t_*t_/(4.0*(w if w>1e-9 else 1e-9))
                    h=lv+(clamped if dv>=0.0 else -clamped)
        cache[key]=h
        return h
    return sample


def make_level_fn(ground,lines=()):
    """Continuous path-level field across all intersections, forks and bends.

    Blends cross-section elevations over all centre-line segments within influence radius using a C1 smoothstep
    weight, then floors against the local exact ground stencil so relief never pokes through and junctions never tear.
    """
    r_core,r_out=1.45,3.5
    inv_span=1.0/(r_out-r_core)
    cell=4.0;inv_cell=1.0/cell
    seg_data=[];bins={}
    for line in lines:
        for a,b in zip(line,line[1:]):
            dx,dy=b[0]-a[0],b[1]-a[1];ln=math.hypot(dx,dy)
            if ln>1e-6:
                idx=len(seg_data)
                seg_data.append((a[0],a[1],dx/ln,dy/ln,ln))
                x0=int(math.floor((min(a[0],b[0])-r_out)*inv_cell))
                x1=int(math.floor((max(a[0],b[0])+r_out)*inv_cell))
                y0=int(math.floor((min(a[1],b[1])-r_out)*inv_cell))
                y1=int(math.floor((max(a[1],b[1])+r_out)*inv_cell))
                for ix in range(x0,x1+1):
                    for iy in range(y0,y1+1):
                        bins.setdefault((ix,iy),[]).append(idx)
    cache={};seg_cache={}
    def level(x,y):
        key=(int(x*1000.0),int(y*1000.0))
        hit=cache.get(key)
        if hit is not None:return hit
        g_local=max(ground(x,y),ground(x+0.45,y),ground(x-0.45,y),ground(x,y+0.45),ground(x,y-0.45))
        near=bins.get((int(math.floor(x*inv_cell)),int(math.floor(y*inv_cell))))
        w_sum=0.0;h_sum=0.0
        if near:
            for idx in near:
                ax,ay,ux,uy,ln=seg_data[idx]
                proj=(x-ax)*ux+(y-ay)*uy
                if proj<0.0:proj=0.0
                elif proj>ln:proj=ln
                cx=ax+ux*proj;cy=ay+uy*proj
                d=math.hypot(x-cx,y-cy)
                if d>=r_out:continue
                if d<=r_core:w=1.0
                else:
                    t=(d-r_core)*inv_span
                    w=1.0-t*t*(3.0-2.0*t)
                # Cache cross-section max at 5 cm station resolution along each segment.
                skey=(idx,int(proj*20.0+0.5))
                h_cross=seg_cache.get(skey)
                if h_cross is None:
                    h_cross=max(ground(cx-uy*s,cy+ux*s) for s in (-1.15,-0.575,0.0,0.575,1.15))
                    seg_cache[skey]=h_cross
                h_seg=h_cross if h_cross>g_local else g_local
                w_sum+=w;h_sum+=w*h_seg
        if w_sum>=1.0:
            h_blend=h_sum/w_sum
        else:
            h_common=max(g_local,ground(x+0.8,y),ground(x-0.8,y),ground(x,y+0.8),ground(x,y-0.8),
                         ground(x+0.566,y+0.566),ground(x-0.566,y+0.566),ground(x+0.566,y-0.566),ground(x-0.566,y-0.566))
            h_blend=h_sum+(1.0-w_sum)*h_common if w_sum>0.0 else h_common
        val=(h_blend if h_blend>g_local else g_local)+PATH_LIFT
        cache[key]=val
        return val
    return level


def surface_mesh(terrain,surfaces,foundations=(),materials=None,cables=(),lines=(),piers=(),grade=None,docks=()):
    """Built paths and commons, crops on their terraces, then steps and cables (`foundations.py`).
    A path surface stands at its level (`lift` above it); a crop, which carries its angle as a fourth value, lies
    `lift` above its terrace with its UVs along it. `lines` are the paths' centre lines. Returns vertices,
    indices and the walkable index count: structure triangles follow the walkable ones."""
    import foundations as supports
    from shapely.geometry.polygon import orient
    from shapely.prepared import prep
    vertices=[];indices=[]
    edge_shape=None;turn=None
    ground=exact_sampler(terrain,grade)
    from thresholds import raised_level
    level=raised_level(make_level_fn(ground,lines),docks)
    site_limit=terrain.half-terrain.cell
    def crop_ground(p):
        if abs(p[0])<site_limit and abs(p[1])<site_limit:return ground(*p)
        return terrain.height(*p)
    def height(p,lift):
        # A turned surface on the site's edge reads the regional export beyond it, as the guideway does.
        return crop_ground(p)+lift if turn is not None else level(*p)+lift
    def triangle(a,b,c,material,lift):
        # Boundary segmentation makes long narrow borders triangulate locally.
        # Bisect only the longest edge; four-way splitting wastes most vertices
        # across a 0.18 m stone course while trying to refine its length.
        edges=[math.dist(a,b),math.dist(b,c),math.dist(c,a)]
        max_e=max(edges)
        if max_e>4.5:
            k=int(np.argmax(edges));p,q,r=[a,b,c][k:]+[a,b,c][:k]
            midpoint=((p[0]+q[0])*0.5,(p[1]+q[1])*0.5)
            triangle(p,midpoint,r,material,lift);triangle(midpoint,q,r,material,lift)
            return
        za,zb,zc=height(a,lift),height(b,lift),height(c,lift)
        # Adaptively bisect any built-path triangle whose linear plane dips close to a convex earthwork crest.
        if turn is None and max_e>0.7:
            probes=((((a[0]+b[0])*0.5,(a[1]+b[1])*0.5),(za+zb)*0.5),
                    (((b[0]+c[0])*0.5,(b[1]+c[1])*0.5),(zb+zc)*0.5),
                    (((c[0]+a[0])*0.5,(c[1]+a[1])*0.5),(zc+za)*0.5),
                    (((a[0]+b[0]+c[0])/3.0,(a[1]+b[1]+c[1])/3.0),(za+zb+zc)/3.0))
            if any(zt<ground(*pt)+0.035 for pt,zt in probes):
                k=int(np.argmax(edges));p,q,r=[a,b,c][k:]+[a,b,c][:k]
                midpoint=((p[0]+q[0])*0.5,(p[1]+q[1])*0.5)
                triangle(p,midpoint,r,material,lift);triangle(midpoint,q,r,material,lift)
                return
        xyz=[(a[0],a[1],za),(b[0],b[1],zb),(c[0],c[1],zc)]
        n=np.cross(np.subtract(xyz[1],xyz[0]),np.subtract(xyz[2],xyz[0]));n/=max(float(np.linalg.norm(n)),1e-12)
        if n[2]<0:n=-n
        start=len(vertices)
        if turn is not None:
            c,s=math.cos(turn),math.sin(turn)
            vertices.extend([(*p,*n,(p[0]*c+p[1]*s)*.5,(p[1]*c-p[0]*s)*.5,material,1.0) for p in xyz])
        else:
            vertices.extend([(*p,*n,edge_shape.boundary.distance(Point(p[0],p[1])) if material==surfaces[0][1] else p[0]*.5,p[1]*.5,material,1.0) for p in xyz])
        indices.extend([start,start+1,start+2])
    rims=[]
    for shape,material,lift,*angle in surfaces:
        turn=angle[0] if angle else None
        pieces=list(shape.geoms) if hasattr(shape,'geoms') else [shape]
        for poly in pieces:
            if poly.is_empty:continue
            poly=poly.segmentize(2.8)
            edge_shape=poly
            tris=constrained_delaunay_triangles(poly)
            for tri in tris.geoms:
                a,b,c=list(tri.exterior.coords)[:3];triangle(a,b,c,material,lift)
            if turn is None and lift>=CURB_M:rims.append(orient(poly))
    mesh=supports.Mesh(vertices,indices)
    # Classify every curb edge individually: inner curb steps face the lower paving surface, while outer
    # edges (and any pinched outer edges of `whole` lacking a border ribbon) drop SKIRT_M into exact graded ground.
    inner_shapes=[shape for shape,_,lift,*angle in surfaces if not angle and lift<CURB_M]
    whole_shapes=[shape for shape,_,lift,*angle in surfaces if not angle]
    inner=unary_union(inner_shapes) if inner_shapes else Polygon()
    whole=unary_union(whole_shapes) if whole_shapes else Polygon()
    p_inner=prep(inner);p_whole=prep(whole)
    wall=(materials or {}).get('wall',surfaces[0][1] if surfaces else 0)  # a plan without paths (the lunar spaceport)
    def skirt_bottom(p,q,ox,oy):
        mx,my=(p[0]+q[0])*0.5,(p[1]+q[1])*0.5
        g_mid=min(ground(mx,my),ground(mx+ox*0.35,my+oy*0.35))
        gp=min(ground(p[0],p[1]),ground(p[0]+ox*0.35,p[1]+oy*0.35),g_mid)
        gq=min(ground(q[0],q[1]),ground(q[0]+ox*0.35,q[1]+oy*0.35),g_mid)
        return gp-SKIRT_M,gq-SKIRT_M
    for poly in rims:
        for ring in [poly.exterior,*poly.interiors]:
            coords=list(ring.coords)
            for p,q in zip(coords,coords[1:]):
                dx,dy=q[0]-p[0],q[1]-p[1];length=math.hypot(dx,dy)
                if length<1e-6:continue
                ox,oy=dy/length,-dx/length;out=(ox,oy,0.0)
                mx,my=(p[0]+q[0])*0.5,(p[1]+q[1])*0.5
                step=(p_inner.contains(Point(mx+ox*0.04,my+oy*0.04))
                      or p_inner.contains(Point(mx+ox*0.015,my+oy*0.015)))
                top=[level(*p)+CURB_M,level(*q)+CURB_M]
                if step:
                    # Drop slightly below the lower path surface so triangle interpolation never opens a hairline crack.
                    mesh.face([(*p,level(*p)-0.04),(*q,level(*q)-0.04),(*q,top[1]),(*p,top[0])],out,wall)
                else:
                    bp,bq=skirt_bottom(p,q,ox,oy)
                    mesh.face([(*p,bp),(*q,bq),(*q,top[1]),(*p,top[0])],out,wall)
    # Seal any exposed outer edges of `inner` where `whole.buffer(-0.18)` pinched off the border ribbon.
    if not inner.is_empty:
        border_u=unary_union(rims) if rims else Polygon()
        p_border_buf=prep(border_u.buffer(0.02))
        for ipoly in (list(inner.geoms) if hasattr(inner,'geoms') else [inner]):
            if ipoly.is_empty:continue
            ipoly=orient(ipoly.segmentize(2.8))
            for ring in [ipoly.exterior,*ipoly.interiors]:
                coords=list(ring.coords)
                for p,q in zip(coords,coords[1:]):
                    dx,dy=q[0]-p[0],q[1]-p[1];length=math.hypot(dx,dy)
                    if length<1e-6:continue
                    ox,oy=dy/length,-dx/length;mx,my=(p[0]+q[0])*0.5,(p[1]+q[1])*0.5
                    if p_border_buf.contains(Point(mx,my)):continue
                    if p_whole.contains(Point(mx+ox*0.04,my+oy*0.04)):continue
                    bp,bq=skirt_bottom(p,q,ox,oy)
                    mesh.face([(*p,bp),(*q,bq),(*q,level(*q)+0.01),(*p,level(*p)+0.01)],(ox,oy,0.0),wall)
    supports.build(mesh,terrain,foundations,materials or {},cables,piers,ground=ground)
    walkable=len(indices)
    return np.asarray(vertices,dtype='<f4'),np.asarray(indices+mesh.structure,dtype='<u4'),walkable


def write_plan(out,report,surfaces,bits,terrain,grade):
    report['terrain_source']=str(terrain.path)
    vertices,indices,walkable=surface_mesh(terrain,surfaces,report['foundations'],report['foundation_materials'],report['cables'],
                                           report['road_lines']+report['access_lines'],report.get('pier_members',()),grade=grade,docks=report.get('access_docks',()))
    out.mkdir(parents=True,exist_ok=True)
    # The guideway's tree-free corridor beyond the land grid (CITYCOR1): segment count, half width, segments.
    corridor=report['transport'].get('corridor') or {}
    if corridor.get('segments'):
        with (out/'corridor.bin').open('wb') as f:
            f.write(struct.pack('<8sIf',b'CITYCOR1',len(corridor['segments']),corridor['half_width_m']))
            for segment in corridor['segments']:f.write(struct.pack('<4f',*segment))
    elif (out/'corridor.bin').exists():(out/'corridor.bin').unlink()
    # The engine grades its relief with the same pads (CityGrade.hlsli): one index cell per 32nd of the land grid.
    report['earthworks']['grading']=grade.write(out/'grading.bin',(-terrain.half,-terrain.half),terrain.half*2/32)
    # Version 4 appends the walkable index count: posts, beams, rails and walls follow it.
    # Version 5 appends fittings by placement. Banks without fittings remain byte-compatible.
    joints=report.get('concourse',{}).get('joints',[])
    with (out/'scene.bin').open('wb') as f:
        f.write(struct.pack('<8s2I2d3I4fI',b'CITYSCN1',5 if joints else 4,terrain.seed,terrain.lat,terrain.lon,len(report['instances']),len(vertices),len(indices),*report['land_grid'],walkable))
        f.write(bits.tobytes())
        for p in report['instances']:f.write(struct.pack('<I5f',p['model'],*p['position'],p['yaw'],p['tint']))
        f.write(vertices.tobytes());f.write(indices.tobytes())
        if joints:
            f.write(struct.pack('<I',len(joints)))
            for joint in joints:
                f.write(struct.pack('<IIf',joint['index'],{'bend':1,'tee':2}[joint['kind']],joint['angle']))
    report['street_triangles']=len(indices)//3;report['scene_sha256']=hashlib.sha256((out/'scene.bin').read_bytes()).hexdigest()
    report['planner_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    report['composition_sha256']=hashlib.sha256(Path(__file__).with_name('settlement.py').read_bytes()).hexdigest()
    report['thresholds_sha256']=hashlib.sha256(Path(__file__).with_name('thresholds.py').read_bytes()).hexdigest()
    report['masterplan_sha256']=hashlib.sha256(Path(__file__).with_name('masterplan.py').read_bytes()).hexdigest()
    (out/'layout.json').write_text(json.dumps(report,indent=2)+'\n')
    # A compact standalone plan is functional evidence, not a beauty render.
    colours={'residential':'#bea87b','civic':'#d5824e','core':'#ca7e46','mixed':'#bc8664','garden':'#82a17a','food':'#b6bf77','arrival':'#69949c','transport':'#69949c','agriculture':'#80a36f','public':'#d6c7a9',
             'farm':'#b6bf77','cliff_foot':'#ca7e46','cliff_top':'#bea87b','cliff_face':'#bea87b'}
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="-512 -512 1024 1024">','<rect x="-512" y="-512" width="1024" height="1024" fill="#142c28"/>','<g transform="scale(1,-1)">']
    for line in report['road_lines']:
        svg.append('<polyline points="'+' '.join(f'{x:.3f},{y:.3f}' for x,y in line)+'" fill="none" stroke="#617b73" stroke-width="2.7" stroke-linejoin="round"/>')
    for p in report['instances']:
        x,y,_=p['position'];r=4 if p['zone']=='public' else 3 if p['id']=='growing_bed' else 6
        svg.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{r}" fill="{colours[p["zone"]]}"/>')
    for polygon in report['parcels']:svg.append('<polygon points="'+' '.join(f'{x:.3f},{y:.3f}' for x,y in polygon)+'" fill="none" stroke="#d6c7a9" stroke-width=".5"/>')
    svg.append('</g></svg>');(out/'plan.svg').write_text('\n'.join(svg))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--terrain',type=Path,required=True);parser.add_argument('--library',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--seed',type=int,default=11072026)
    from thresholds import load_library
    args=parser.parse_args();terrain=Terrain(args.terrain);library=load_library(args.library)
    report,surfaces,bits,grade=build_plan(terrain,library,args.seed)
    if not report['connected_pedestrian_network']:raise ValueError('Disconnected pedestrian network')
    if not any(p['zone'] in ['core','garden','mixed'] for p in report['instances']):raise ValueError('No supported residential parcels')
    write_plan(args.out,report,surfaces,bits,terrain,grade)
    print(json.dumps({'instances':len(report['instances']),'parcels':len(report['parcels']),
                      'rejected':len(report['rejected']),'street_triangles':report['street_triangles']},indent=2))


if __name__=='__main__':main()
