"""Manufactured finishes fitted to the H3.1 scan in hero_shell_tripo.

All geometry uses the same metre / +Z space as the normalized parent sculpture.
The cut, lining, finish and walk surface share a single profile at each interface.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


Z = Vector((0, 0, 1))
GROUND, UPPER = 0.600, 3.935
WELL = Vector((0.95, 2.40, 0.0))
RADIUS = 1.18
RISERS = 18
START, END = 202.0, -68.0
PORCH = Vector((2.42, -0.45, GROUND))
REAR = Vector((-1.85, 6.45, 2.00))


def connect(bm, row, following, loop=False):
    for i in range(len(row) if loop else len(row) - 1):
        j = (i + 1) % len(row)
        bm.faces.new((row[i], row[j], following[j], following[i]))


def sweep(bm, sections, loop=False, closed=True, cap=True):
    """Sweep one welded section, including the corner and seam vertices."""
    strips = [[bm.verts.new(p) for p in section] for section in sections]
    for row, following in zip(strips, strips[1:]):
        connect(bm, row, following, closed)
    if loop:
        connect(bm, strips[-1], strips[0], closed)
    elif closed and cap:
        bm.faces.new(list(reversed(strips[0])))
        bm.faces.new(strips[-1])
    return strips


def prism(bm, perimeter, offset):
    sweep(bm, (perimeter, [p + offset for p in perimeter]))


def cutter(name, perimeter, offset):
    bm = bmesh.new()
    prism(bm, perimeter, offset)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def oval(a):
    x, y = math.cos(a), math.sin(a)
    return Vector((x * abs(x) ** -0.35 if x else 0, y * abs(y) ** -0.35 if y else 0))


def polar(degrees):
    a = math.radians(degrees)
    return Vector((math.cos(a), math.sin(a), 0))


def arch(radius, spring, rise, base, segments=32):
    return [(-radius, base)] + [
        (-radius * math.cos(a), spring + rise * math.sin(a))
        for a in np.linspace(0.0, math.pi, segments + 1)
    ] + [(radius, base)]


def cut_door():
    u, n = polar(-12), polar(-102)
    contour = arch(1.15, 1.405, 1.055, -.045)
    return cutter('Cut_Entry', [PORCH + u*x + Z*z + n*1.25 for x, z in contour], -n*2.7)


def cut_well():
    return cutter('Room_Stair', [WELL + polar(k*7.5)*RADIUS + Z*2.8 for k in range(48)], Z*2.3)


def cut_steps():
    # The scan rises from a wide first tread to a narrower porch at the top.
    # Excise the full irregular flight before fitting any stone.
    section = [(-1.25, -7.6), (2.90, -7.6), (2.67, -5.0), (2.63, -3.27),
               (1.80, -3.18), (0.50, -3.20), (-0.22, -3.46), (-0.87, -4.98)]
    return cutter('Cut_Flight', [Vector((x, y, -0.8)) for x, y in section], Z*1.9)



def valley_bed():
    """Blend the two scans along the spring line of the roof garden.

    The section table follows the two lips of the pinch in the original H3.1
    shell. The union is made on the full solid, before carving rooms or PVs.
    Columns are x, front y, back y, centre z and half depth, in metres.
    """
    sections = (
        (-3.86,  .28,  .56, 4.52, .11),
        (-3.62,  .04,  .64, 4.51, .16),
        (-3.27, -.19,  .58, 4.48, .17),
        (-2.85, -.37,  .51, 4.43, .18),
        (-2.42, -.53,  .39, 4.35, .19),
        (-1.90, -.79,  .21, 4.24, .20),
        (-1.46,-1.05,  .01, 4.16, .19),
        (-1.10,-1.33, -.22, 4.09, .185),
        (-.78, -1.78, -.33, 4.03, .17),
        (-.48, -2.29, -.37, 3.99, .17),
        (-.19, -2.86, -.39, 3.95, .19),
        (.16,  -3.27, -.41, 3.91, .21),
        (.48,  -3.41, -.50, 3.84, .19),
        (.78,  -3.50, -.73, 3.77, .18),
        (1.04, -3.49,-1.12, 3.69, .16),
        (1.40, -3.24,-1.56, 3.61, .10))
    bm = bmesh.new()
    # The original oval planter support is retained as a second SDF island.
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.)
    transform = (Matrix.Translation((-1.05,-2.54,3.742)) @
                 Matrix.Rotation(math.radians(-23),4,'Z') @
                 Matrix.Diagonal((1.74,.674,.23,1.)))
    bmesh.ops.transform(bm, matrix=transform, verts=bm.verts)
    contour = [oval(k*math.tau/28) for k in range(28)]
    sweep(bm, [[Vector((x, .5*(a+b)+.5*(b-a)*t, z+dz*v))
                for t,v in contour] for x,a,b,z,dz in sections])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new('Roof_Garden_Bed')
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new('Heal_Bed', mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def finish_slab(mesh):
    """Level the cast deck while preserving the original turned perimeter."""
    p = np.empty((len(mesh.vertices), 3), dtype='f4')
    mesh.vertices.foreach_get('co', p.ravel())
    x, y, z = p.T
    # Roll the survey tolerance gently into the lip and jambs, without folding faces.
    zone = np.minimum(np.clip((6.3 - x)/0.6, 0, 1), np.clip((1.2 - y)/0.7, 0, 1))
    zone *= np.clip((x+7.61)/.42,0.,1.)
    flat = np.interp(z, (0.42, 0.55, 0.58, 0.664, 0.87), (0.42, 0.549, 0.582, 0.586, 0.87))
    z += zone * (np.where((z > .42) & (z < .87), flat, z) - z)
    mesh.vertices.foreach_set('co', p.ravel())
    mesh.update()


def curtain(curve, count, frames, reveals, glazing, fins, tracks, opened=(), shade=None,
            recess=.16):
    """Use one station table for each planar pane and both halves of its rebate."""
    u, n = curve['u_vec'], curve['n_vec']
    us, lo, hi, depths = (curve[key] for key in ('u', 'zlo', 'zhi', 'n_glass'))
    edges = np.linspace(us[0], us[-1], count+1)
    planes = np.interp(edges, us, depths) - recess
    # The east bay turns inward at the rear rather than terminating on the
    # tangent of the outer overhang. Its last panel remains a single plane.
    east_return = shade and u.x < .8
    if east_return:
        planes[-1] -= 1.455
    stations = np.unique(np.round(np.r_[us, edges], 6))
    # A seal, double return and bronze stop are formed around the *same* edge as
    # the glass. At the almond tips, taper the stop instead of crossing its rails.
    width = .070 if opened else .171
    def at(x):
        low, high = float(np.interp(x, us, lo)), float(np.interp(x, us, hi))
        w = min(width, (high-low)*.26)
        depth = float(np.interp(x, edges, planes))
        return (GROUND if opened else low+w), high-w, u*x+n*depth

    teal, metal = [], []
    for side in (-1, 1):
        for x in stations[:: -side]:
            low, high, p = at(x)
            sill = opened and side < 0
            z = low if side < 0 else high
            ht = min(width, (float(np.interp(x, us, hi))-float(np.interp(x, us, lo)))*.26)
            # Shift end sections horizontally into the surrounding shell.
            du = max(0., 1.-(x-us[0])/.34)-max(0., 1.-(us[-1]-x)/.34)
            direction = Z*side - u*du
            w = .014 if sill else ht
            lip = .101 if opened else .14
            # The front reveal crosses a curved corner at its eastern end.
            # Continue only the inside flange behind that wall return.
            deep = .162*max(0., 1.-(us[-1]-x)/.63) if shade and u.x>.8 else 0.
            seat = p+Z*z
            # Roll the reveal around the receding sill into the end plate.
            turn = np.clip((x-edges[-2])/.47, 0, 1) if east_return else 0.
            offset = u*(turn*(.201 if side < 0 else .084)*min(1., (us[-1]-x+.015)/.208))
            teal.append([seat+direction*(w*.64+.17)-n*(.397+deep),
                         seat+direction*(w*.64+.157-.062*turn)+n*(recess+lip)+offset,
                         seat+direction*w+n*(recess+.05)+offset*.71,
                         seat+n*.043, seat-n*.061, seat+direction*(w*.32)-n*(.31+deep)])
            ridge = .006 if sill else .024
            metal.append([seat-n*.054+direction*.019, seat+n*.054+direction*.019,
                          seat+n*.054-direction*(ridge*.68), seat+n*.038-direction*ridge,
                          seat-n*.044-direction*ridge, seat-n*.054-direction*(ridge*.66)])
    sweep(reveals, teal, loop=True)
    sweep(frames, metal, loop=True)

    for i, x in enumerate(edges):
        if i-1 in opened and i in opened:
            continue
        low, high, center = at(x)
        normal = (u + n * float(np.interp(x, edges, np.gradient(planes, edges)))).normalized()
        tangent = Z.cross(normal)
        # Extruded mullion with 5 mm eased corners.
        ring = [center + normal*dn + tangent*dt + Z*(low-.024)
                for dn, dt in ((-.026,-.049),(.026,-.049),(.031,-.044),(.031,.044),
                               (.026,.049),(-.026,.049),(-.031,.044),(-.031,-.044))]
        prism(frames, ring, Z*(high-low+.048))

    for i in range(count):
        a,b = edges[i:i+2]
        knots = [at(v) for v in stations if a-1e-5 <= v <= b+1e-5]
        if i in opened:
            for d in (-.080,.080):
                sweep(tracks, [[p+n*(d+v)+Z*(zl+h) for v,h in
                                 ((-.009,0),(.009,0),(.009,.007),(-.009,.007))]
                               for zl,_,p in (knots[0],knots[-1])])
            continue
        rows = [[glazing.verts.new(p+Z*z) for z in (zl,zh)] for zl,zh,p in knots]
        for left,right in zip(rows, rows[1:]):
            glazing.faces.new((left[0],right[0],right[1],left[1]))

    # A full-depth end plate carries the tapered top and bottom stops through
    # the complete opening. It closes the notch even at a tight double curvature.
    for sign, x in ((-1,us[0]),(1,us[-1])):
        low, high, p = at(x)
        reach = .205 if opened else .097
        rim = [p+u*(sign*off)+n*depth+Z*(low-.065)
               for off,depth in ((-.019,-.33),(reach,-.33),(reach,recess+.13),
                                 (.018 if opened else .027,recess+.13),
                                 (-.040 if opened else -.019,.223 if opened else .10))]
        prism(reveals,rim,Z*(high-low+.144))
    if shade:
        first,last,number = shade
        centers = np.linspace(us[0]+first*np.ptp(us),us[0]+last*np.ptp(us),number)
        if u.x>.8:
            centers = np.append(centers, us[-1]-.374)
        for x in centers:
            low, high, p = at(x)
            tang = (u + n*float(np.interp(x,edges,np.gradient(planes, edges)))).normalized()
            axis = tang.cross(Z)
            if axis.dot(n)<0:
                axis = -axis
            axis.rotate(Matrix.Rotation(math.radians(14),3,'Z'))
            across = Z.cross(axis)
            # A square blade end projects through a rising sill. Scribe both
            # bevelled ends against the actual shoulder across the whole blade.
            rims = [[], []]
            for dt,dn in ((-.024,-.136),(.024,-.136),(.036,-.122),(.036,.122),
                          (.026,.136),(-.026,.136),(-.036,.122),(-.036,-.122)):
                q = p+across*dt+axis*(.199+dn)
                station = q.dot(u)
                zl,zh,origin = at(station)
                depth = (q-origin).dot(n)
                h = min(width, (float(np.interp(station,us,hi))-float(np.interp(station,us,lo)))*.26)
                shoulder = np.interp(depth, (.043,recess+.05,recess+.14),
                                     (0.,h,h*.64+.157))
                bed = min(shoulder, h*.64+.12)+.016
                rims[0].append(q+Z*(zl-bed))
                rims[1].append(q+Z*(zh+bed))
            sweep(fins,rims)
            for z in (low,high):
                foot=p+Z*z
                prism(frames,[foot+across*w+axis*s-Z*.023 for w,s in
                             ((-.020,0),(.020,0),(.020,.263),(-.020,.263))],Z*.046)


def rear_window(frames, reveals, glazing, beam, shell):
    """Scribe the two returns to the cast wall while keeping one glazing plane."""
    u,n = polar(4),polar(94)
    centre = REAR-n*.19
    bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())
    def normal(t, r):
        return math.copysign(abs(t)**(2/.65-1.)/r, t)
    # The rake of the rear wall seats both ends of a planar pane inside
    # the shell. Its two limits are set by the spring and sill of the scan.
    def pane_point(x,z):
        return centre+u*x+Z*z-n*(.089+.201*z)
    ring = []
    for k in range(52):
        x,z = oval(k*math.tau/52)
        p = pane_point(2.39*x,.92*z)
        d = (u*normal(x,2.39)+Z*normal(z,.92)).normalized()
        cast = []
        for width in (.108,.146):
            q = p+d*width
            outer = bvh.ray_cast(q+n*1.65,-n,3.)[0]
            inner = bvh.ray_cast(q-n*1.35,n,3.)[0]
            if outer is None or inner is None:
                raise ValueError(f'Unseated rear window at station {k}')
            cast.append(((outer-p).dot(n),(inner-p).dot(n)))
        ring.append((p,d,max(v[0] for v in cast), min(v[1] for v in cast)))
    teal, metal, pane = [],[],[]
    for p,d,front,back in ring:
        crown = max(.096,front+.037)
        inside = min(-.09,back-.032)
        pane.append(glazing.verts.new(p))
        teal.append([p+d*.153+n*(crown-.013), p+d*.134+n*crown,
                     p+d*.046+n*(crown-.004), p+n*.044, p-n*.044,
                     p+d*.044+n*inside, p+d*.145+n*(inside+.015)])
        metal.append([p+d*.026+n*.052,p-d*.032+n*.052,p-d*.032-n*.052,p+d*.026-n*.052])
    sweep(reveals,teal,loop=True)
    sweep(frames,metal,loop=True)
    glazing.faces.new(list(reversed(pane)))
    for x in (-.85,.85):
        beam(frames,pane_point(x,-.92),pane_point(x,.92),.031,.05,up=n)


def door(leaf,frames,reveals,steel,led,beam):
    u,n = polar(-12),polar(-102)
    def pt(x,d,h):
        return PORCH+u*x+n*d+Z*h
    inner, outer = arch(.62,1.65,.73,.011),arch(1.15,1.405,1.055,-.022)
    prism(leaf,[pt(x,.061,h) for x,h in inner],-n*.095)
    trim, lining = [],[]
    for (x,z),(ox,oz) in zip(inner,outer):
        stop,edge = pt(x,0,z),pt(ox,0,oz)
        direction = (edge-stop).normalized()
        # Lined jamb, continuous arched infill and rebate on both faces.
        lining.append([stop+n*.035,edge-direction*.048+n*.035,edge-direction*.040+n*.49,
                       edge+direction*.126+n*.53,edge+direction*.13-n*.36,
                       edge-direction*.025-n*.32,edge-direction*.048-n*.067,stop-n*.067])
        trim.append([stop-direction*.005+n*.075,stop+direction*.035+n*.075,
                     stop+direction*.048+n*.062,stop+direction*.048-n*.076,
                     stop-direction*.005-n*.076])
    sweep(reveals,lining)
    rim=[]
    for x,z in outer:
        p=pt(x,.512,z)
        out=(u*x+Z*max(0.,z-1.405)).normalized()
        rim.append([p+out*d+n*depth for d,depth in
                   ((-.024,-.009),(.081,.014),(.081,.036),(-.024,.009))])
    sweep(frames,rim)
    sweep(frames,trim)
    beam(steel,pt(-1.12,0,.005),pt(1.12,0,.005),.125,.006)
    # Inlaid cedar planking, twin-sided pulls and protected diffuser.
    for sign,face in ((1,.061),(-1,-.034)):
        for x in (-.49,-.37,-.25,-.13,.13,.25,.37,.49):
            top=1.65+.726*math.sqrt(1.-(x/.62)**2)
            beam(frames,pt(x,face,.012),pt(x,face,top),.0019,.0015,up=n)
        d=face+sign*.009
        beam(frames,pt(0,d,.16),pt(0,d,2.22),.024,.012,up=n)
        beam(led,pt(0,d+.013*sign,.184),pt(0,d+.013*sign,2.195),.013,.003,up=n)
        def handle(h,off):
            return pt(-.40,face+sign*off,h)
        for h in (.84,1.46):
            beam(steel,handle(h,-.003),handle(h,.065),.012,.012)
        prism(steel,[handle(.78,.065)+polar(i*30)*.016 for i in range(12)],Z*.74)
        beam(frames,pt(.784,.047*sign,1.13),pt(.784,.047*sign,1.26),.035,.035,up=n)
        beam(led,pt(.784,.083*sign,1.165),pt(.784,.083*sign,1.222),.004,.003,up=n)


def soffit(shell, timber, frames, led):
    """Trace the underside and the bicycle niche as one laminated lining."""
    bvh = BVHTree.FromObject(shell,bpy.context.evaluated_depsgraph_get())
    rays = 34
    rows = []
    for y in np.linspace(-4.39,-2.16,15):
        eye=Vector((3.42,y,1.80))
        lower=Vector((eye.x,y,.70))
        base=bvh.ray_cast(lower,(1,0,0),3.7)[0]
        if base is None:
            raise ValueError(f'No return at porch station {y:.2f}')
        end=math.atan2(.70-eye.z,base.x-eye.x)
        row=[]
        for a in np.linspace(math.radians(95.-5.*((y+3.275)/1.115)**2),end,rays):
            ray=Vector((math.cos(a),0,math.sin(a)))
            hit=bvh.ray_cast(eye,ray,3.8)[0]
            if hit is None:
                raise ValueError(f'No soffit at {tuple(eye)}, {a:.2f}')
            row.append(hit-ray*.064)
        # Turn the edge into the crease of the arch, away from the door.
        row[0] = row[0] + (row[0]-eye).normalized()*.058
        row.append(Vector((base.x-.06,y,.562)))
        rows.append(row)
    for _ in range(2):
        rows=[[p if i in (0,len(row)-1) else .25*(row[i-1]+2*p+row[i+1])
               for i,p in enumerate(row)] for row in rows]
    sides=[]
    for row in rows:
        underside=[timber.verts.new(p) for p in row]
        if sides:
            connect(timber,sides[-1],underside)
        sides.append(underside)
    # Reveal around the cut edge. The lining has no exposed paper-thin edge.
    for rim in (sides[0],sides[-1],[r[0] for r in sides]):
        backing=[]
        for v in rim:
            eye=Vector((3.42,v.co.y,1.8))
            backing.append(timber.verts.new(v.co+(v.co-eye).normalized()*.10))
        connect(timber,rim,backing)

    def stripe(bm,row,depth,halfwidth):
        sections=[]
        for p in row:
            inward=(Vector((3.42,p.y,1.8))-p).normalized()
            sections.append([p+inward*s+Vector((0,d,0))
                             for d,s in ((-halfwidth,depth-.008),(halfwidth,depth-.008),
                                         (halfwidth,depth),(-halfwidth,depth))])
        sweep(bm,sections)

    # Recessed linear lights are held by the joint of two adjacent laminates.
    stripe(frames,rows[2][1:18],.009,.030)
    stripe(led,rows[2][1:18],.014,.016)
    stripe(frames,rows[11][4:21],.009,.025)
    stripe(led,rows[11][4:21],.014,.014)
    for row in rows[1:14]:
        if row is rows[2] or row is rows[11]:
            continue
        groove=[]
        for p in row:
            inward=(Vector((3.42,p.y,1.8))-p).normalized()
            groove.append([p+inward*.003+Vector((0,off,0)) for off in (-.003,.003)])
        sweep(frames,groove,closed=False)
    # Flush downlight follows the return above the bicycle.
    top=[]
    for row in rows[2:13]:
        p=next(a.lerp(b,(2.14-a.z)/(b.z-a.z)) for a,b in zip(row,row[1:]) if b.z<=2.14<a.z)
        top.append([p+Vector((x,0,dz)) for x,dz in
                    ((-.044,-.035),(-.044,.020),(.023,.020),(.023,-.035))])
    sweep(frames,top)
    sweep(led,[[s[0]+Vector((dx,0,dz)) for dx,dz in
                ((.009,-.005),(.009,.001),(.042,.001),(.042,-.005))] for s in top])


def top_slab(bm,outline,z,bottom,bevel=.014):
    """One stone blank. Chamfers keep the upper walk contour planar."""
    center=sum(outline,Vector())/len(outline)
    outer=[p+Z*(z-bevel) for p in outline]
    top=[p+Z*z+(center-p).normalized()*bevel for p in outline]
    sweep(bm,([p+Z*bottom for p in outline],outer,top))


def approach(steps,bollards,lamps):
    # The sides sit inside the SDF cut. The broad, elliptical leading edge
    # follows the change of sweep between the raw stair and the path.
    for j in range(4):
        t=j/3
        cx=.98+.05*t
        width=2.045-.155*t
        nose=-6.93+.655*j
        rise=.18+.14*j
        outline=[]
        for angle in np.linspace(0,math.pi,28):
            x=-math.cos(angle)
            outline.append(Vector((cx+width*x,nose+.33*(1.-math.sin(angle))-.05*x,0)))
        back=nose+1.00 if j!=3 else -2.90
        outline.append(Vector((2.85,back-.08,0)))
        if j==3:
            # Follow the rolled edge of the deck, sharing the lead-in to
            # the porch apron with a smooth return instead of a square notch.
            outline.extend(Vector((x,y,0.)) for x,y in (
                (.213,-2.90),(.18,-3.18),(.105,-3.39),(-.012,-3.65),
                (-.167,-3.90),(-.375,-4.13),(-.62,-4.34),(-.805,-4.475)))
        else:
            outline.append(Vector((cx-width,back,0)))
        top_slab(steps,outline,rise+.002,-.08 if j==0 else .015)
        # Recessed toe-kick lighting under a continuous raised nosing.
        ribbon=[]
        for p in outline[1:27]:
            ribbon.append([p+Vector((0,v,rise+h)) for v,h in (
                (-.006,-.047),(.005,-.047),(.005,-.036),(-.006,-.036))])
        sweep(lamps,ribbon)

    # Continuous stone apron from the top landing to the door and bike bay.
    apron=[(.30,-3.36),(.86,-4.32),(2.20,-4.38),(3.86,-4.65),(4.38,-4.36),
           (4.72,-4.11),(4.68,-3.30),(4.85,-2.62),(5.16,-2.35),(5.33,-1.80),
           (4.86,-1.05),(3.68,-.60),(2.60,-.41),(1.33,-.184),(.29,-.33)]
    top_slab(steps,[Vector((x,y,0.)) for x,y in apron],GROUND,.545)
    # A raised sill receives the garden path at +14 cm. The city owns the
    # remainder of the approach, including its bend and terrain support.
    top_slab(steps,[Vector((x,y,0.)) for x,y in (
        (.21,-7.21),(2.62,-7.21),(2.88,-6.42),(-.37,-6.42))],.15,-.063)

    # Two-part bronze caps leave the diffuser visible through the annular gap.
    for x,y in ((-1.24,-7.09),(3.195,-6.84),(-2.35,-7.15)):
        for bm,radius,z1,z2 in ((bollards,.058,-.12,.388),(lamps,.044,.384,.52),
                                (bollards,.058,.518,.559),(bollards,.076,-.023,.052)):
            prism(bm,[Vector((x+radius*math.cos(a),y+radius*math.sin(a),z1))
                      for a in np.linspace(0,math.tau,14,endpoint=False)],Z*(z2-z1))


def level_portal_soffit(mesh):
    xyz=np.empty((len(mesh.vertices),3),dtype='f4')
    mesh.vertices.foreach_get('co',xyz.ravel())
    x,y,z=xyz.T
    # Bridge the variable Tripo undercut with an eased rebate for the lining.
    falloff=np.clip(np.minimum.reduce(((x-.66)/.6, (3.64-x)/.7, (y+4.33)/.9, (.27-y)/.9)),0.,1.)
    falloff*=np.clip(np.minimum((z-3.10)/.60,(4.40-z)/.48),0.,1.)
    z-=.228*falloff*falloff*(3.-2.*falloff)
    mesh.vertices.foreach_set('co',xyz.ravel())
    mesh.update()


def upper_contour(shell,z):
    """Recover the room boundary from a horizontal slice of the reduced parent."""
    bm=bmesh.new()
    bm.from_mesh(shell.data)
    cut=bmesh.ops.bisect_plane(bm,geom=[*bm.verts,*bm.edges,*bm.faces],
                               plane_co=(0,0,z),plane_no=Z,dist=1e-6)
    edges={e for e in cut['geom_cut'] if isinstance(e,bmesh.types.BMEdge)}
    loops=[]
    while edges:
        e=edges.pop()
        first,v=e.verts
        ring=[first.co.copy()]
        while v!=first:
            ring.append(v.co.copy())
            e=next((e for e in v.link_edges if e in edges),None)
            if e is None:
                raise ValueError('Open intersection through bedroom floor')
            edges.remove(e)
            v=e.other_vert(v)
        if len(ring)>2:
            loops.append(ring)
    bm.free()
    probe=Vector((3.,1.))
    def contains(ring):
        crossings=0
        for a,b in zip(ring,ring[1:]+ring[:1]):
            if (a.y>probe.y)!=(b.y>probe.y):
                x=a.x+(probe.y-a.y)*(b.x-a.x)/(b.y-a.y)
                crossings+=int(x>probe.x)
        return bool(crossings%2)
    def area(ring):
        return sum(a.x*b.y-b.x*a.y for a,b in zip(ring,ring[1:]+ring[:1]))*.5
    rim=min((r for r in loops if contains(r)),key=lambda r:abs(area(r)))
    if area(rim)<0:
        rim.reverse()
    if not 35.<area(rim)<114.:
        raise ValueError(f'Unexpected upper deck area {area(rim):.2f}')
    # Remove almost-collinear vertices, then extend the parquet into the wall.
    simplified=[]
    for p in rim:
        if not simplified or (p-simplified[-1]).length>.036:
            simplified.append(p)
    result=[]
    for i,p in enumerate(simplified):
        tang=simplified[(i+1)%len(simplified)]-simplified[i-1]
        result.append(p+tang.cross(Z).normalized()*.030)
    return result


def floors(bm, perimeter, ring=None):
    """Tessellate the exact cut with a real void for the stairwell."""
    from mathutils.geometry import tessellate_polygon
    loops=[perimeter] if not ring else [perimeter,ring]
    verts=[bm.verts.new(p) for path in loops for p in path]
    for tri in tessellate_polygon(loops):
        face=bm.faces.new([verts[i] for i in tri])
        face.normal_update()
        if face.normal.z<0:
            face.normal_flip()
    if ring:
        lip=verts[-len(ring):]
        connect(bm,lip,[bm.verts.new(p-Z*.125) for p in ring],True)


def ground_deck(bm):
    # The inner edge seats underneath the sliding track; the two returns terminate
    # inside the load-bearing portion of the source, short of its exterior skin.
    xy=[(-8.14,-2.36),(-7.50,-2.22),(-4.06,-1.30),(-1.0,-.38),(.74,.218),
        (1.38,-.16),(3.63,-.64),(3.88,.55),(4.43,.93),(4.43,3.98),
        (3.64,4.52),(2.6,5.13),(1.2,5.68),(-.6,6.03),(-1.93,5.97),
        (-3.81,5.55),(-5.4,4.65),(-6.90,3.15),(-7.80,1.52),(-8.3,.12)]
    floors(bm,[Vector((x,y,GROUND)) for x,y in xy])


def upper_deck(bm,shell):
    perimeter=upper_contour(shell,UPPER)
    ring=[WELL+polar(-k*7.5)*(RADIUS-.042)+Z*UPPER for k in range(48)]
    floors(bm,perimeter,ring)


def tread_section(index):
    a=START+(END-START)*(index/RISERS)
    h=GROUND+(UPPER-GROUND)*(index/RISERS)
    return a,h


def stair(oak,steel,glass):
    """Use one flight definition for treads, glass, stringer and walk mesh."""
    # Tapered treads with eased 7 mm arrises and rounded outer ends.
    for j in range(RISERS):
        a,_=tread_section(j)
        b,z=tread_section(j+1)
        footprint=[WELL+polar(t)*1.107 for t in np.linspace(b-.55,a+.55,4)]
        footprint.extend((WELL+polar(a+.55)*.17,WELL+polar(b-.55)*.17))
        top_slab(oak,footprint,z,z-.056,.007)
        center=WELL+polar(.5*(a+b))*.72
        triangle=[center+polar(t)*.048+Z*(z-.165) for t in range(0,360,45)]
        prism(steel,triangle,Z*.113)

    # The top landing turns *towards* the bedroom. Its exit is clear of the balustrade.
    fan=[WELL+polar(t)*(RADIUS-.037) for t in np.linspace(-119.,END,11)]
    fan.extend((WELL+polar(END)*.14,WELL+polar(-119)*.14))
    top_slab(oak,fan,UPPER,UPPER-.125,.005)
    prism(steel,[WELL+polar(i*18)*.166+Z*.56 for i in range(20)],Z*(UPPER+.46))

    def helix(bm,r,off,section):
        sweep(bm,[[WELL+polar(a)*(r+dx)+Z*(h+off+dz) for dx,dz in section]
                  for a,h in (tread_section(k*.5) for k in range(2*RISERS+1))])
    hand=[(.032*math.cos(i*math.tau/8),.027*math.sin(i*math.tau/8)) for i in range(8)]
    helix(steel,.72,-.074,[(-.056,-.055),(.056,-.055),(.056,.055),(-.056,.055)])
    helix(oak,1.106,1.002,hand)
    helix(oak,.184,1.002,hand)
    # Continuous bent glass on a thin shoe embedded into the tread edge.
    contacts=[]
    for j in range(2*RISERS+1):
        a,z=tread_section(j*.5)
        contacts.append([WELL+polar(a)*1.109+Z*(z+dz) for dz in (.008,.991)])
    sweep(glass,contacts,closed=False)
    helix(steel,1.104,.047,[(-.018,-.024),(.018,-.024),(.018,.024),(-.018,.024)])

    # A returned rail and base shoe follow the actual cut, with an opening at the landing.
    angles=np.linspace(END,241.,45)
    rim=[WELL+polar(a)*1.187+Z*UPPER for a in angles]
    sweep(glass,[[p,p+Z*.989] for p in rim],closed=False)
    for bm,height,shape in ((oak,1.,hand),(steel,.024,[(-.021,-.025),(.021,-.025),(.021,.025),(-.021,.025)])):
        sweep(bm,[[p+polar(a)*dx+Z*(height+dz) for dx,dz in shape] for p,a in zip(rim,angles)])
    # Substantial fascia caps the cut concrete soffit of the stairwell.
    sweep(steel,[[WELL+polar(i*7.5)*r+Z*h for r,h in
                  ((1.134,3.827),(1.222,3.827),(1.222,3.406),(1.134,3.406))]
                 for i in range(48)],loop=True)


def stair_collision(tris):
    # Match the climb to the same rise used by the trimmed treads.
    def strip(points):
        for (a,b),(c,d) in zip(points,points[1:]):
            for tri in ((a,b,d),(a,d,c)):
                if (b-a).cross(c-a).z<0:
                    tri=tri[::-1]
                tris.append([[round(v,3) for v in p] for p in tri])
    strip([[WELL+polar(a)*r+Z*z for r in (.19,1.116)]
           for a,z in (tread_section(k*.5) for k in range(2*RISERS+1))])
    strip([[WELL+polar(a)*r+Z*UPPER for r in (.16,1.145)]
           for a in np.linspace(-119.,END,11)])


def spout_basis(features):
    points=features['spout_pts']
    x,y=np.median(points[:,:2],axis=0)
    center=Vector((x,y,0.))
    out=(center-Vector((-3.,-2.5,0))).normalized()
    return center,out,Z.cross(out)


def cut_rill(features):
    p,n,u=spout_basis(features)
    ring=[p+n*s+u*off+Z*.420 for s,off in ((-.62,-.302),(1.6,-.27),(1.6,.27),(-.62,.302))]
    return cutter('Cut_Overflow',ring,Z*.44)


def rainwater(features,trough,water,basin):
    center,out,across=spout_basis(features)
    rows=[]
    stream=[]
    for f in np.linspace(0,1,7):
        z=.518-.018*f
        base=center+out*(-.63+f*1.67)+Z*z
        w=.255-.047*f
        rows.append([base+across*x+Z*h for x,h in
            ((-w-.076,-.122),(w+.076,-.122),(w+.076,.077),(w+.018,.077),
             (w,0),(-w,0),(-w-.018,.077),(-w-.076,.077))])
        stream.append((base+Z*.019,w+.005))
    sweep(trough,rows)
    tip,half=stream[-1]
    pool_z=.073
    # Gravity arc. Integrate the sheet width continuously into the splash zone.
    for t in np.linspace(0,1,17)[1:]:
        p=tip+out*(.405*t)-Z*((tip.z-pool_z)*t*t+.012*t)
        stream.append((p,half*(1.-.19*t+.29*t*t)))
    impact=stream[-1][0]
    distance=0.
    strips=[]
    uv={}
    for i,(p,width) in enumerate(stream):
        if i:
            distance+=(p-stream[i-1][0]).length
        row=[]
        for t in np.linspace(-1,1,9):
            corrugation=.003*math.sin(11.*t+distance*7.)*min(1.,i/6.)
            v=water.verts.new(p+across*(t*width)+Z*corrugation)
            uv[v]=(100+t*width,-10.-distance)
            row.append(v)
        if strips:
            connect(water,strips[-1],row)
        strips.append(row)

    pond=center+out*1.45
    rim=[]
    waterline=[]
    for a in np.linspace(0,math.tau,64,endpoint=False):
        wob=1.+.12*math.sin(2*a+.7)+.07*math.cos(3*a-.4)
        delta=Vector((2.15*wob*math.cos(a),1.38*wob*math.sin(a),0))
        d=delta.normalized()
        rim.append([pond+delta+d*dr+Z*z for dr,z in
                    ((.34,-.16),(.32,.048),(.23,.110),(.045,.126),
                     (-.005,.111),(-.028,.058),(-.18,-.21))])
        p=pond+delta+Z*pool_z
        v=water.verts.new(p)
        uv[v]=(100+p.x-impact.x,p.y-impact.y)
        waterline.append(v)
    wall=sweep(basin,rim,loop=True,closed=False)
    basin.faces.new([row[-1] for row in wall])
    water.faces.new(waterline)
    # Absolute UV offset identifies the impact-centred water convention after
    # glTF import. The curtain carries signed cross-sheet and arc coordinates.
    layer=water.loops.layers.uv.new('UVMap')
    for f in water.faces:
        for loop in f.loops:
            loop[layer].uv=uv[loop.vert]
    print('Rainwater impact',tuple(round(v,3) for v in impact))


def worktop(stone,oak,metal,glass,p,rot):
    """Cut the same radiused sink opening through both faces of the worktop."""
    def pt(x,y,h):
        return p+rot @ Vector((x,y,h))

    def outline(x,y,rx,ry,r,h):
        result=[]
        for i,(dx,dy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            c=pt(x+(rx-r)*dx,y+(ry-r)*dy,h)
            result.extend(c+rot @ (polar(a)*r) for a in np.linspace(i*90,(i+1)*90,5))
        return result

    # Framed cabinet, leaving the basin unobstructed. Three matched banks
    # of recessed drawers face the working side of the island.
    prism(oak,[pt(x,y,.035) for x,y in
               ((-1.10,-.367),(1.10,-.367),(1.10,.36),(-1.10,.36))],Z*.608)
    for y in (-.395,.387):
        prism(oak,[pt(x,y+dy,.012) for x,dy in
                   ((-1.15,-.021),(1.15,-.021),(1.15,.021),(-1.15,.021))],Z*.868)
    for x in (-.756,0.,.756):
        for h1,h2 in ((.05,.362),(.37,.656),(.664,.870)):
            prism(oak,outline(x,.416,.373,.015,.006,h1),Z*(h2-h1))
            prism(metal,outline(x,.442,.128,.012,.008,h2-.039),Z*.011)
    def counter(h,inset):
        return outline(0,-.05,1.2-inset,.49-inset,.018,h)
    def sink(h,inset):
        return outline(-.52,.02,.296-inset,.207-inset,.050,h)
    # Continuous return to the underside. No concealed solid below the sink.
    sweep(stone,[counter(.879,.002),counter(.925,0),counter(.931,.006),
                 sink(.931,0),sink(.879,0)],loop=True)
    tub=sweep(metal,[sink(.923,-.007),sink(.933,-.007),sink(.935,.005),
                     sink(.926,.014),sink(.768,.021),sink(.754,.043)],
              closed=True,cap=False)
    metal.faces.new(tub[-1])
    drain=pt(-.52,.108,.755)
    prism(glass,[drain+polar(i*18)*.039 for i in range(20)],Z*.002)
    prism(metal,[drain+polar(i*18)*.033+Z*.002 for i in range(20)],Z*.002)

    # Sweep the swan-neck around its bend rather than intersecting straight bars.
    bend=[(0.,.926),(0.,1.161)]
    bend.extend((.104*(1.-math.cos(a)),1.161+.104*math.sin(a))
                for a in np.linspace(0,math.pi,15)[1:])
    bend.append((.208,1.116))
    rows=[]
    for i,(dy,z) in enumerate(bend):
        tangent=Vector((0.,-bend[min(i+1,len(bend)-1)][0]+bend[max(i-1,0)][0],
                        bend[min(i+1,len(bend)-1)][1]-bend[max(i-1,0)][1])).normalized()
        side=tangent.cross(Vector((1,0,0)))
        center=pt(-.52,.288-dy,z)
        rows.append([center+rot @ ((Vector((math.cos(a),0,0))+side*math.sin(a))*.014)
                     for a in np.linspace(0,math.tau,10,endpoint=False)])
    sweep(metal,rows)
    for radius,h1,h2 in ((.032,.929,.946),(.025,.942,1.054)):
        prism(metal,[pt(-.52,.288,h1)+polar(k*30)*radius for k in range(12)],Z*(h2-h1))
    prism(metal,outline(-.472,.288,.046,.006,.003,1.038),Z*.013)

    # A flush cooktop, fine concentric zone markings and touch strip.
    prism(glass,outline(.52,.02,.37,.25,.016,.929),Z*.011)
    for x,y,r in ((.36,.018,.154),(.691,.073,.118)):
        center=pt(x,y,.9406)
        sweep(metal,[[center+polar(a)*rr for rr in (r-.0016,r)]
                     for a in np.linspace(0,360,40,endpoint=False)],loop=True,closed=False)
    prism(metal,outline(.696,-.148,.074,.002,.001,.9405),Z*.0006)

def fair_scan(m, apertures):
    """Fair residual fin roots extending outside the fitted upper reveals."""
    xyz=np.empty((len(m.vertices),3),dtype='f4')
    m.vertices.foreach_get('co',xyz.ravel())
    start=xyz.copy()
    active=np.zeros(len(xyz))
    for name in ('eye_front','eye_right'):
        aperture=apertures[name]
        u=xyz @ np.array(aperture['u_vec'])
        n=xyz @ np.array(aperture['n_vec'])
        stations=aperture['u']
        sample=lambda k: np.interp(u,stations,aperture[k])
        front=n-sample('n_glass')
        span=np.minimum(u-stations[0],stations[-1]-u)
        weight=np.clip((span+.09)/.23,0,1)*np.clip((front+.084)/.19,0,1)
        weight*=np.clip((.7-front)/.3,0,1)
        for side,edge in ((1,'zhi'),(-1,'zlo')):
            gap=side*(xyz[:,2]-sample(edge))
            required=(.165 if side>0 else .238)+np.clip(.46-span,0,.46)*.12
            gain=np.maximum(0,(required-gap)*.86)
            gain*=np.clip((gap+.05)/.085,0,1)
            xyz[:,2]+=side*gain*weight
            active=np.maximum(active,weight*np.clip((.46-gap)/.2,0,1)*np.clip((gap+.01)/.10,0,1))
    edge=np.empty((len(m.edges),2),dtype='i4')
    m.edges.foreach_get('vertices',edge.ravel())
    a,d=np.vstack((edge,edge[:,::-1])).T
    mask=active[a]>.001
    a,d=a[mask],d[mask]
    count=np.bincount(a,minlength=len(xyz))
    for _ in range(7):
        delta=np.zeros_like(xyz)
        np.add.at(delta,a,xyz[d]-xyz[a])
        xyz+=delta*(.57*active/np.maximum(count,1))[:,None]
    # A thin fin can fold as the lip relaxes. Keep orientation and a minimum
    # area on every source triangle by damping only its incident vertices.
    m.calc_loop_triangles()
    faces=np.empty((len(m.loop_triangles),3),dtype='i4')
    m.loop_triangles.foreach_get('vertices',faces.ravel())
    def vectors(p):
        a,b,c=p[faces.T]
        return np.cross(b-a,c-a)
    reference=vectors(start)
    threshold=.04*np.sum(reference*reference,axis=1)
    for _ in range(12):
        bad=np.sum(reference*vectors(xyz),axis=1)<threshold
        if not bad.any():
            break
        indices=np.unique(faces[bad])
        xyz[indices]=(xyz[indices]+start[indices])*.5
    xyz = blend_lips(xyz.astype('f8'), edge, apertures)
    m.vertices.foreach_set('co',xyz.astype('f4').ravel())
    m.update()


def blend_lips(xyz, edge, apertures):
    """Relax the scanned outer lip, leaving the glass seat and roof fixed."""
    def fade(v):
        t = np.clip(v, 0., 1.)
        return t*t*(3.-2.*t)

    active = np.zeros(len(xyz))
    for name in ('eye_front', 'eye_right'):
        aperture = apertures[name]
        u = xyz @ np.array(aperture['u_vec'])
        n = xyz @ np.array(aperture['n_vec'])
        stations = aperture['u']
        front = n-np.interp(u, stations, aperture['n_glass'])
        span = np.minimum(u-stations[0], stations[-1]-u)
        envelope = fade((span+.25)/.29)*fade((front+.08)/.21)*fade((1.10-front)/.51)
        for side, key in ((1,'zhi'), (-1,'zlo')):
            gap = side*(xyz[:,2]-np.interp(u, stations, aperture[key]))
            weight = envelope*fade((gap+.07)/.16)*fade((.62-gap)/.28)
            active = np.maximum(active, weight)


    # A wider strip beneath the turning jamb carries the old cast fin roots.
    # Feather this into the adjacent skin without moving either glazing seat.
    ap = apertures['eye_front']
    u = xyz @ np.array(ap['u_vec'])
    stations = ap['u']
    n = xyz @ np.array(ap['n_vec'])
    front = n-np.interp(u,stations,ap['n_glass'])
    gap = np.interp(u,stations,ap['zlo'])-xyz[:,2]
    shoulder = (fade((u-stations[-1]+1.72)/.6)*fade((stations[-1]-u+.27)/.32) *
                fade((front+.08)/.21)*fade((1.3-front)/.51) *
                fade((gap+.08)/.16)*fade((.78-gap)/.35))

    def relax(envelope, amount, passes):
        i,j = np.vstack((edge,edge[:,::-1])).T
        mask = envelope[i] > 1e-5
        i,j = i[mask],j[mask]
        weights = envelope/np.maximum(np.bincount(i,minlength=len(xyz)),1)
        for _ in range(passes):
            delta = np.zeros_like(xyz)
            np.add.at(delta, i, xyz[j]-xyz[i])
            xyz[:] += amount*delta*weights[:,None]

    relax(active, .57, 9)
    relax(shoulder, .50, 13)

    # Recess the cast edge behind the sliding-door head. Do not disturb the
    # adjacent slab, threshold or the wall supporting the inside floor.
    if 'lower_front' in apertures:
        ap = apertures['lower_front']
        u = xyz @ np.array(ap['u_vec'])
        n = xyz @ np.array(ap['n_vec'])
        h = xyz[:,2]-np.interp(u, ap['u'], ap['zhi'])
        d = n-np.interp(u, ap['u'], ap['n_glass'])
        shoulder = (fade((.23-abs(u-ap['u'][-1]))/.15) *
                    fade((.28-abs(d))/.14)*fade((.26-abs(h))/.17))
        xyz -= np.array(ap['n_vec'])*(.047*shoulder[:,None])
        x,y,z = xyz.T
        entry = (fade((x-.88)/.56)*fade((4.04-x)/.38) *
                 fade((y+1.97)/.69)*fade((-.27-y)/.32) *
                 fade((z-2.36)/.47)*fade((3.42-z)/.08))
        relax(entry,.42,5)

    # Round off the start of the cove where the two roof slopes meet.
    x,y,z = xyz.T
    crest = (fade((x+4.48)/.42)*fade((-2.04-x)/.38) *
             fade((.62-abs(x+y+3.34))/.42) *
             fade((.40-abs(z-4.64-.15*(x+3.24)))/.26))
    i,j = np.vstack((edge,edge[:,::-1])).T
    i,j = i[crest[i] > 0],j[crest[i] > 0]
    weight = 1./(.012+np.sum((xyz[i]-xyz[j])**2,axis=1))
    weight /= np.bincount(i,weights=weight,minlength=len(xyz))[i]
    for _ in range(4):
        delta = np.zeros_like(xyz)
        np.add.at(delta, i, (xyz[j]-xyz[i])*weight[:,None])
        xyz += .44*delta*crest[:,None]
    return xyz
