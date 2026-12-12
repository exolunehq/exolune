"""Fitted photovoltaic laminates on a generated, doubly curved support.

A measured plan outline is shared by the glass, gasket, bevel and flashing.
All heights are solved on the actual support mesh at the requested LOD.
Coordinates are in metres, local Z up.
"""
from collections import Counter
import math

import bmesh
import numpy as np
from mathutils.bvhtree import BVHTree

from surface_contacts import upward_triangles, overlap


def directions(count):
    theta = np.arange(count) * (math.tau / count)
    return np.column_stack((np.cos(theta), np.sin(theta)))


def connected_patch(points, pitch=.105):
    """Keep the largest painted field. A bare strip separates different roofs."""
    xy = np.floor(points[:, :2]/pitch).astype('i4')
    counts = Counter(map(tuple, xy))
    remaining = set(counts)
    islands = []
    while remaining:
        todo = [remaining.pop()]
        group = set(todo)
        while todo:
            x, y = todo.pop()
            for cell in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                if cell in remaining:
                    group.add(cell)
                    remaining.remove(cell)
                    todo.append(cell)
        islands.append(group)
    largest = max(islands, key=lambda group: sum(counts[pt] for pt in group))
    return points[[tuple(p) in largest for p in xy]]


def fair_outline(control):
    """Distribute a fixed edge budget by the curvature of a periodic cubic."""
    t = np.arange(12)[None,:,None]/12
    a,b,c,d = [np.roll(control,k,axis=0)[:,None,:] for k in (1,0,-1,-2)]
    xy = (((1-t)**3*a + (4-6*t*t+3*t**3)*b + (1+3*t+3*t*t-3*t**3)*c + t**3*d)/6).reshape(-1,2)
    segments = np.roll(xy,-1,axis=0)-xy
    ds = np.linalg.norm(segments,axis=1)
    tangent = segments/ds[:,None]
    bend = np.linalg.norm(np.roll(tangent,-1,axis=0)-tangent,axis=1)
    # Sagitta scales with the square of the spacing. Keep long, almost
    # straight spans sampled too, since the support has vertical curvature.
    weight = ds*np.sqrt(.24+bend/ds)
    stations = np.r_[0,np.cumsum(weight)]
    samples = np.arange(len(control))*stations[-1]/len(control)
    return np.column_stack([np.interp(samples,stations,np.r_[p,p[0]]) for p in xy.T])


def fit(points, support, z_range, inset, segments, rings):
    """Estimate a rounded support contour from the source's material mask."""
    cloud = connected_patch(points)
    xy = cloud[:, :2].astype(float)
    origin = xy.mean(axis=0)
    _, vectors = np.linalg.eigh(np.cov((xy-origin).T))
    u = vectors[:,1]
    if u[0] < 0:
        u *= -1
    rays = directions(segments)
    normals = directions(96)
    # Robust support lines reject isolated texels from the scan.
    spans = np.array([np.percentile((xy-origin) @ v, 99.55) - inset for v in normals])
    radii = (spans[None, :] / np.maximum(rays @ normals.T, 1.e-6)).min(axis=1)
    # A saddle may hide the lower panel. Approach the eave from the exposed
    # centre. Never bridge one safe interval to another underneath the dome.
    for i, ray in enumerate(rays):
        for r in np.arange(0., radii[i]+.32, .055):
            p, normal, _, _ = support.ray_cast((*list(origin + r*ray), z_range[1]+10.), (0,0,-1))
            if p is None or not z_range[0] < p.z < z_range[1] or normal.z < .55:
                radii[i] = min(radii[i], r-.31)
                break
    if radii.min() < .55:
        raise ValueError('No continuous exposed solar field in the source')
    # Fair the setback with a periodic filter. Narrow indentations become a
    # concave transition with enough radius for the outside of the flashing.
    stop = radii + .09
    for _ in range(14):
        radii = np.minimum(stop, .50*radii+.25*(np.roll(radii,1)+np.roll(radii,-1)))
    # Ease the ends of the clamped arc without changing the order of samples.
    for _ in range(4):
        radii = .5*radii + .25*(np.roll(radii,1)+np.roll(radii,-1))
    outline = fair_outline(origin + rays*radii[:,None])
    return dict(origin=origin.tolist(), u=u.tolist(), outline=outline.tolist(),
                rings=rings, height=list(z_range), points=len(cloud))


def plan(field, level):
    """Concentric contours, joined by angle. Every boundary edge occurs once."""
    outline = np.asarray(field['outline'])
    center = np.asarray(field['origin'])
    def contour(n, fraction):
        local = np.column_stack([np.interp(np.arange(n)/n, np.arange(len(p))/len(p), p, period=1.)
                                 for p in (outline-center).T])
        return center + local*fraction

    rings = max(3, round(field['rings'] * [1., .82, .62, .43, .32][level]))
    nlast = round(len(outline)*[1., .80, .62, .42, .30][level])
    verts = [center]
    faces = []
    prev = [0]
    for ring in range(1,rings+1):
        m, n = len(prev), max(6, round(nlast*ring/rings))
        cur = np.arange(len(verts),len(verts)+n)
        verts.extend(contour(n, ring/rings))
        a = b = 0
        while b < n or (a < m and m > 1):
            if m == 1 or (b+.5)*m <= (a+.5)*n:
                faces.append((prev[a%m],cur[b%n],cur[(b+1)%n]))
                b += 1
            else:
                faces.append((prev[a%m],cur[b%n],prev[(a+1)%m]))
                a += 1
        prev = cur
    # Each new course starts precisely on the preceding edge. The final
    # course dives into the support and seals the entire perimeter.
    loop = np.array(verts)[prev]
    edges = np.roll(loop,-1,axis=0)-loop
    normals = edges[:,[1,0]] * [1,-1]
    normals /= np.linalg.norm(normals,axis=1)[:,None]
    miter = normals+np.roll(normals,1,axis=0)
    miter /= (miter*normals).sum(axis=1)[:,None]
    profile = [(.012,.009),(.049,.009),(.064,-.003)] if level <= 1 else [(.064,0.)]
    frame = []
    zoffset = [0.]*len(verts)
    for width, rise in profile + [(profile[-1][0], -.10)]:
        row = np.arange(len(verts),len(verts)+nlast)
        verts.extend(loop + width*miter)
        zoffset.extend([rise]*nlast)
        for i in range(nlast):
            j = (i+1)%nlast
            frame.extend(((prev[i],row[i],row[j]),(prev[i],row[j],prev[j])))
        prev = row
    return np.asarray(verts),np.asarray(faces),np.asarray(frame),nlast,np.array(zoffset)


def roof_surface(raw):
    coords = np.ascontiguousarray(raw[:,:3].reshape(-1,3))
    return BVHTree.FromPolygons(coords.tolist(),np.arange(len(coords)).reshape(-1,3).tolist(),
                                all_triangles=True)


def fit_height(tree, xy, band):
    """A vertical offset avoids folded triangles when the scan normal changes."""
    h, slope = [], []
    for x,y in xy:
        p, normal, *_ = tree.ray_cast((x,y,band[1]+10.),(0,0,-1))
        if p is None or not band[0] < p.z < band[1] or normal.z < .12:
            raise ValueError(f'Solar field has no unobstructed support at {x:.3f}, {y:.3f}')
        h.append(p.z)
        slope.append(normal.z)
    return np.array(h), np.array(slope)


def envelope(roof, panel, triangles, gap):
    """Solve exact linear vertical inequalities on intersecting triangles.

    Both faces are affine above the clipped polygon. Its vertices include the
    edge crossings that vertex rays and a triangle-centre test can miss.
    """
    base, normal = roof
    lo = base[:,:,:2].min(axis=1)
    hi = base[:,:,:2].max(axis=1)
    near = ((lo <= panel[:,:2].max(axis=0)+.001) & (hi >= panel[:,:2].min(axis=0)-.001)).all(1)
    lo, hi, base, normal = lo[near], hi[near], base[near], normal[near]
    delta = np.zeros(len(panel))
    minimum = float('inf')
    pairs = 0
    for ids in triangles:
        tri = panel[ids]
        xy = tri[:,:2]
        n = np.cross(tri[1]-tri[0],tri[2]-tri[0])
        if n[2] <= 1e-8:
            raise ValueError('Fold in photovoltaic surface or its rolled edge')
        candidates = np.flatnonzero(((lo <= xy.max(0)+1e-7)&(hi >= xy.min(0)-1e-7)).all(1))
        for i in candidates:
            clipped = overlap(xy,base[i,:,:2])
            if not clipped:
                continue
            points = np.asarray(clipped)
            zglass = tri[0,2] - ((points-xy[0]) @ n[:2])/n[2]
            zbase = base[i,0,2] - ((points-base[i,0,:2]) @ normal[i,:2])/normal[i,2]
            distance = (zglass-zbase).min()
            minimum = min(minimum,distance)
            if distance < gap:
                delta[ids] = np.maximum(delta[ids],gap-distance)
            pairs += 1
    if not pairs:
        raise ValueError('Empty solar contact')
    return delta, float(minimum), pairs


def construct(field, level, tree, roof):
    xy, glass, rim, n, offsets = plan(field, level)
    h, nz = fit_height(tree,xy,field['height'])
    z = h + .043/np.maximum(.60,nz) + offsets
    # Reduce the influence of individual scan triangles on reflections.
    # The bead shares the rim's height gradient, even on a steep shoulder.
    idx = int(glass.max()) + 1
    border = np.arange(idx-n,idx)
    height = z.copy()
    for _ in range(3):
        v = height[border]
        height[border] = .5*v+.25*(np.roll(v,1)+np.roll(v,-1))
    z[border] = .65*z[border]+.35*height[border]
    for start in range(idx,len(xy)-n,n):
        z[start:start+n] = z[border]+offsets[start]+h[start:start+n]-h[border]
    panel = np.column_stack((xy,z))
    gap = .013
    adjust, minimum, pairs = envelope(roof,panel,np.vstack((glass,rim[:-2*n])),gap)
    # The lip must keep its profile after compensation. The source and LODs
    # are solved independently, so a change of roof tessellation cannot pierce it.
    bezel = adjust[idx-n:-n].reshape(-1,n)
    lift = bezel.max(axis=0)
    bezel[:] = np.maximum(lift,.45*np.maximum(np.roll(lift,1),np.roll(lift,-1)))
    if adjust.max() > [.050,.070,.10,.17,.32][level]:
        raise ValueError(f'Excessive roof compensation {adjust.max():.4f} m on LOD{level}')
    panel[:,2] += adjust
    panel[-n:,2] = h[-n:]-[.038,.052,.065,.09,.13][level]
    if (panel[-n:,2] >= panel[-2*n:-n,2]).any():
        raise ValueError('Inverted flashing')
    return panel,glass,rim,dict(perimeter=n,level=level,clearance_before_m=minimum,
        clearance_guaranteed_m=max(minimum,gap),correction_m=float(adjust.max()),
        overlay_pairs=pairs,triangles=len(glass)+len(rim))


def build(shell, features, mats, link):
    """Use only the original draft's painted footprints and the repaired shell."""
    import bpy
    tree = BVHTree.FromObject(shell,bpy.context.evaluated_depsgraph_get())
    shell.data.calc_loop_triangles()
    xyz = np.asarray([v.co[:] for v in shell.data.vertices])
    faces = np.asarray([tri.vertices[:] for tri in shell.data.loop_triangles])
    roof = upward_triangles(xyz[faces].reshape(-1,3))
    specs = []
    parts = [bmesh.new(), bmesh.new()]
    for key,band,inset,n,rings in [('pv_lower',(2.55,4.57),.22,70,9),('pv_upper',(5.,9.),.26,96,14)]:
        points = features[key]
        points = points[points[:,0]<-1.15] if key=='pv_lower' else points[(points[:,2]>5.05)&(points[:,0]>-.60)]
        field = fit(points,tree,band,inset,n,rings)
        panel,glass,rim,report = construct(field,0,tree,roof)
        field['contact'] = report
        print('ROOF',key,report,flush=True)
        specs.append(field)
        u = np.asarray(field['u'])
        axes = np.column_stack((u,[-u[1],u[0]]))
        uv = ((panel[:,:2]-field['origin']) @ axes)/(8*.166)
        for mesh,triangles in zip(parts,(glass,rim)):
            layer = mesh.loops.layers.uv.get('UVMap') or mesh.loops.layers.uv.new('UVMap')
            verts = {k:mesh.verts.new(panel[k]) for k in np.unique(triangles)}
            for tri in triangles:
                face = mesh.faces.new(tuple(verts[k] for k in tri))
                for loop,k in zip(face.loops,tri):
                    loop[layer].uv = uv[k]
    cells = link('solar_pv_arrays',parts[0],mats['solar'],smooth=False,auto_uv=False)
    for p in cells.data.polygons:
        p.use_smooth = True
    edging = link('solar_pv_frames',parts[1],mats['frame'],sharp_deg=39.,uv_scale=1.)
    if BVHTree.FromObject(cells,bpy.context.evaluated_depsgraph_get()).overlap(tree):
        raise ValueError('Photovoltaic surface intersects roof')
    return [cells,edging],dict(support=shell.name,cells=cells.name,edging=edging.name,fields=specs)



def project_channels(source, triangles, points, field, glass):
    """Retain the source texture space and transfer only local lightmap charts."""
    from mathutils import Vector
    from mathutils.geometry import barycentric_transform
    tree, src = source
    out = np.empty((len(triangles),3,11),dtype='<f4')
    tri = points[triangles]
    out[:,:,:3] = tri
    out[:,:,8] = src[0,0,8]
    geometric = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    geometric /= np.linalg.norm(geometric,axis=1)[:,None]
    u = np.asarray(field['u'])
    axes = np.column_stack((u,[-u[1],u[0]]))
    canvas = ((points[:,:2]-field['origin']) @ axes)/(8*.166)
    canvas[:,1] = 1.-canvas[:,1]

    def project(p):
        hit, _, face, _ = tree.find_nearest(Vector(p))
        original = src[face]
        weights = barycentric_transform(hit, *(Vector(x) for x in original[:,:3]),
                                        Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1)))
        return np.array(weights) @ original

    attrs = {k:project(points[k]) for k in np.unique(triangles)}
    for index, ids in enumerate(triangles):
        original = np.stack([attrs[k] for k in ids])
        if glass:
            n = original[:,3:6]
            out[index,:,3:6] = n / np.linalg.norm(n,axis=1)[:,None]
            out[index,:,6:8] = canvas[ids]
        else:
            out[index,:,3:6] = geometric[index]
            out[index,:,6:8] = original[:,6:8]
        # Never interpolate across unrelated UV islands on a coarse triangle.
        # The thin flashing is already subpixel at the first LOD transition.
        mid = project(tri[index].mean(axis=0))[9:11]
        lm = original[:,9:11]
        if not glass or np.linalg.norm(lm.mean(axis=0)-mid) > .003:
            lm = mid
        out[index,:,9:11] = lm
    return out.reshape(-1,11)


def refit(objects, parts, spec, level):
    """Resample each perimeter once per level, on the actual reduced roof."""
    if not level:
        return [field['contact'] for field in spec['fields']]
    names = [obj.name for obj in objects]
    support = parts[names.index(spec['support'])]
    roof = upward_triangles(support)
    tree = roof_surface(support)
    slots = [names.index(spec[key]) for key in ('cells','edging')]
    inputs = [(roof_surface(parts[i]),parts[i].reshape(-1,3,11)) for i in slots]
    outputs = [[],[]]
    reports = []
    for field in spec['fields']:
        panel, glass, rim, report = construct(field, level, tree, roof)
        reports.append(report)
        for i, triangles in enumerate((glass,rim)):
            outputs[i].append(project_channels(inputs[i], triangles, panel, field, i == 0))
    for slot, chunks in zip(slots,outputs):
        parts[slot] = np.concatenate(chunks)
    return reports
