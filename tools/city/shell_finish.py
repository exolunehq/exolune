"""Fair the scan's porch return and recover continuous normals after reduction."""
import numpy as np


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1.e-14)


def gate(t):
    s = np.clip(t, 0., 1.)
    return s*s*(3.-2.*s)


def porch_return(p, normals, edges, faces):
    """Round the buried fold behind the bike. Leave the outside flank fixed.

    Blend across the inside lip only. The line follows the deepest point
    of horizontal sections in the H3.1 scan, in the house's local frame.
    """
    x,y,z = p.T
    ridge = 6.15 - .46*(z-1.34)**2
    radius = np.hypot((x-ridge)/.86,(y+4.98)/.63)
    weight = gate((1.-radius)/.60)*gate((z-.57)/.5)*gate((2.72-z)/.51)
    weight *= gate((.35-normals[:,0])/.53)
    i,j = np.vstack((edges,edges[:,::-1])).T
    i,j = i[weight[i]>0], j[weight[i]>0]
    q = p.copy()
    # The scan has highly uneven sampling. Constrain displacements in
    # metres, with a soft limit at the fillet, and check face orientation.
    for _ in range(2):
        d = q[j]-q[i]
        w = 1./np.sqrt(.0036+(d*d).sum(axis=1))
        w /= np.bincount(i,weights=w,minlength=len(p))[i]
        move = np.zeros_like(p)
        np.add.at(move, i, d*w[:,None])
        q += (.49*weight)[:,None]*move
        r = (q-p)
        q = p + r*np.minimum(1., .075/np.maximum(np.linalg.norm(r,axis=1),1.e-9))[:,None]

    def area(t):
        a,b,c = t[faces.T]
        return np.cross(b-a,c-a)
    ref = area(p)
    for _ in range(15):
        bad = (ref*area(q)).sum(axis=1)<.018*(ref*ref).sum(axis=1)
        if not np.any(bad):
            break
        k = np.unique(faces[bad])
        q[k] = .5*(p[k]+q[k])
    else:
        raise ValueError('Fold in fairing of the porch')
    return q


def fit_normals(p, normal, edges, faces):
    """Fit tangents across a continuous ceramic surface after decimation.

    For a circular section, the sum of the two end normals is orthogonal
    to the chord. Penalise deviations in this condition across smooth
    edges, with a weak membrane term on short edges. Exclude tight folds
    and lock planar surfaces such as the interior floor.
    """
    a,b,c = p[faces.T]
    fn = unit(np.cross(b-a,c-a))
    quality = np.ones(len(p))
    for k in range(3):
        vertex = faces[:,k]
        np.minimum.at(quality,vertex,(fn*normal[vertex]).sum(axis=1))
    fade = gate((quality-.70)/.25)*gate((.999999-quality)/.00012)
    i,j = np.vstack((edges,edges[:,::-1])).T
    chord = unit(p[j]-p[i])
    length = np.linalg.norm(p[j]-p[i],axis=1)
    w = gate(((normal[i]*normal[j]).sum(axis=1)-.68)/.25)
    w *= gate((quality[j]-.65)/.30)
    w /= np.maximum(2.,np.bincount(i,weights=w,minlength=len(p))[i])
    penalty = .12/(1.+(length/.28)**2)
    result = normal.copy()
    for _ in range(10):
        residual = ((result[i]+result[j])*chord).sum(axis=1)
        field = penalty[:,None]*(result[j]-result[i])-chord*residual[:,None]
        delta = np.zeros_like(p)
        np.add.at(delta,i,w[:,None]*field)
        update = result + .56*(delta+.14*(normal-result))
        diff = unit(update)-normal
        clamp = np.minimum(1.,.092/np.maximum(np.linalg.norm(diff,axis=1),1.e-10))
        result = unit(normal+diff*(clamp*fade)[:,None])
    return result


def fair_isolated_tips(p, normals, edges, faces):
    """Remove needle highlights left by three-face fans on smooth sheets.

    Only centre a fan when the neighbouring normals agree with its supporting
    plane. A ridge or a corner must keep its geometric and shading normals.
    """
    i,j = np.vstack((edges,edges[:,::-1])).T
    count = np.bincount(i,minlength=len(p))
    summed = np.zeros_like(p)
    np.add.at(summed,i,normals[j])
    coherence = np.linalg.norm(summed,axis=1)/np.maximum(1,count)
    mean = unit(summed)
    candidates = ((count==3) & (coherence>.89) &
                  ((mean*normals).sum(axis=1)<.88))
    q = p.copy()
    for k in np.flatnonzero(candidates):
        a,b,c = p[j[i==k]]
        area = np.cross(b-a,c-a)
        if abs(area@mean[k]) < .91*np.linalg.norm(area):
            continue
        target = (a+b+c)/3
        if np.linalg.norm(p[k]-target)>.07 or abs((p[k]-target)@mean[k])>.025:
            continue
        # A tiny folded triangle may already face inward. Check the
        # oriented ring against the surrounding sheet, not against it.
        ring = faces[np.any(faces==k,axis=1)]
        if len(ring)!=3:
            continue
        coords = p[ring]
        coords[ring==k] = target
        a,b,c = coords.transpose(1,0,2)
        if np.min(unit(np.cross(b-a,c-a)) @ mean[k]) < .91:
            continue
        q[k] = target
    return q



def fair_skin(mesh):
    mesh.calc_loop_triangles()
    faces = np.array([t.vertices[:] for t in mesh.loop_triangles],dtype='i4')
    edges = np.array([e.vertices[:] for e in mesh.edges],dtype='i4')
    p = np.array([v.co[:] for v in mesh.vertices])
    base = np.array([v.normal[:] for v in mesh.vertices])
    q = porch_return(p,base,edges,faces)
    porch_change = float(np.linalg.norm(p-q,axis=1).max())
    repaired = fair_isolated_tips(q,base,edges,faces)
    tips = int(np.sum(np.linalg.norm(repaired-q,axis=1)>1.e-6))
    q = repaired
    mesh.vertices.foreach_set('co',q.astype('f4').ravel())
    mesh.update()
    current = np.array([v.normal[:] for v in mesh.vertices])
    fitted = fit_normals(q,current,edges,faces)
    mesh.normals_split_custom_set_from_vertices(fitted.tolist())
    mesh.update()
    return dict(porch_max_change_m=porch_change,isolated_tips=tips,
                normals_changed=int((np.linalg.norm(current-fitted,axis=1)>.0001).sum()),
                max_normal_change_deg=float(np.degrees(np.arccos(
                    np.clip((current*fitted).sum(axis=1),-1.,1.))).max()))
