"""Read the same graded city site for Cycles and the native test route."""
from pathlib import Path
import hashlib
import json
import math
import struct
import numpy as np
from grading import pad, distance, soft_clamp, envelope


class Site:
    def __init__(self, bank, index=10):
        self.bank = Path(bank)
        report = json.loads((self.bank/'layout.json').read_text(encoding='utf8'))
        self.anchor = report['anchor']
        self.houses = [p for p in report['instances'] if p['id']=='shell_house']
        self.house = self.houses[index]
        self.origin = np.array(self.house['position'], dtype='f8')
        self.yaw = self.house['yaw']
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        self.axes = np.array(((c, -s), (s, c)))
        data = Path(report['terrain_source']).read_bytes()
        if hashlib.sha256(data).hexdigest()!=report['terrain_sha256']:
            raise ValueError('Ground source changed')
        magic, side, _, *anchor, step = struct.unpack_from('<8s2I3d',data)
        assert magic==b'CITYGRD1' and np.allclose(anchor,self.anchor)
        self.cell = step
        self.heights = np.frombuffer(data,'<f4',offset=40).reshape(side,side)
        raw = (self.bank/'grading.bin').read_bytes()
        tag, count, _, _, knee, rounding, *_ = struct.unpack_from('<8s2I6f', raw)
        assert tag==b'CITYPAD2' and knee==1.5 and rounding==2.
        # CITYPAD2 stores yaw and slope where the original format had cosine and sine.
        self.pads = [pad(cx,cy,yaw,a,b,h,r,talus) for cx,cy,yaw,talus,a,b,r,h in
                     np.frombuffer(raw,'<f4',count*8,40).reshape(-1,8).astype(float)]

    def world(self, pos):
        p = np.asarray(pos,dtype=float)
        return np.r_[self.axes@p[:2], p[2]] + self.origin

    def ground(self, x, y):
        """Return height above the house datum in local metric coordinates."""
        xy = np.stack(np.broadcast_arrays(x,y),axis=-1) @ self.axes.T + self.origin[:2]
        gx,gy = np.moveaxis(xy/self.cell + len(self.heights)//2,-1,0)
        i,j = np.floor(gx).astype(int),np.floor(gy).astype(int)
        if i.min()<0 or j.min()<0 or max(i.max(),j.max())>=len(self.heights)-1:
            raise ValueError('Review outside the placement export')
        u,v = gx-i,gy-j
        h = sum(self.heights[j+b,i+a] * (u if a else 1-u) * (v if b else 1-v)
                for a in range(2) for b in range(2))
        x,y = np.moveaxis(xy,-1,0)
        xmin,xmax,ymin,ymax = x.min(),x.max(),y.min(),y.max()
        for p in self.pads:
            cx,cy,_,_,a,b,_,level,talus = p
            r = math.hypot(a,b) + 60.
            if cx<xmin-r or cx>xmax+r or cy<ymin-r or cy>ymax+r:
                continue
            nearby = (abs(x-cx)<r) & (abs(y-cy)<r)
            if np.ndim(h)==0:
                h = level + soft_clamp(h-level,envelope(distance(p,x,y),talus))
            elif np.any(nearby):
                h[nearby] = level + soft_clamp(h[nearby]-level,envelope(distance(p,x[nearby],y[nearby]),talus))
        return h - self.origin[2]

    def paths(self):
        data = (self.bank/'scene.bin').read_bytes()
        fmt = '<8s2I2d3I4fI'
        magic, version, _, _, _, count, nv, ni, *rest = struct.unpack_from(fmt,data)
        assert magic==b'CITYSCN1' and version==4
        offset = struct.calcsize(fmt) + 256*256//8 + count*24
        coords = np.frombuffer(data,'<f4',nv*10,offset).reshape(-1,10)[:,:3] - self.origin
        coords[:,:2] = coords[:,:2] @ self.axes
        tris = np.frombuffer(data,'<u4',ni,offset+nv*40).reshape(-1,3)
        local = (np.abs(coords[:,:2]).max(1)<16.) & (np.abs(coords[:,2])<2.)
        tri = tris[local[tris].all(1)]
        vertices, inverse = np.unique(tri.ravel(),return_inverse=True)
        return coords[vertices],inverse.reshape(-1,3)
