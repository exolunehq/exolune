"""Fit two pocket leaves to the framed cabin door of the reviewed V9 GLB."""
from collections import defaultdict

from mathutils.geometry import delaunay_2d_cdt, tessellate_polygon
import numpy as np


# Ship metres. The 40 mm pressure partition has two different perimeters.
# The airlock liner returns to Y=-.272, leaving the pocket off centre.
FRONT, REAR, CENTRE = -.300, -.260, -.283
FLOOR = -1.240
LEAVES = ((-1, 93), (1, 94))   # Live offsets are +/- .412 m along ship X.


def shoulder(radius):
    a = np.linspace(0., np.pi/2, 13)
    return np.column_stack((.260 + radius*np.cos(a), .450 + radius*np.sin(a)))


def wall_perimeter(triangles):
    """Trace the original cap boundary. Keep each join to the surrounding liner."""
    edges = {(a, b) for tri in triangles for a, b in zip(tri, np.roll(tri, -1))}
    boundary = [(a, b) for a, b in edges if (b, a) not in edges]
    successor = dict(boundary)
    start = min(successor)
    loop = [start]
    while successor[loop[-1]] != start:
        loop.append(successor[loop[-1]])
        if len(loop) > len(boundary):
            raise ValueError('Branch in the V9 partition outline')
    if len(loop) != len(boundary):
        raise ValueError('The V9 bulkhead no longer has a solid cap')
    return loop


def add_cabin_door(vertex, indices, draws, materials):
    """Modify the transport alone, preserving the original material batches."""
    if np.isin(vertex[:, 14], [slot for _, slot in LEAVES]).any():
        raise ValueError('V9 cabin pose slots are already occupied')
    faces = indices.reshape(-1, 3)
    material = np.repeat([m for _, _, m in draws], [count//3 for _, count, _ in draws])
    xyz = vertex[faces, :3]
    keep = np.ones(len(faces), dtype=bool)
    added = defaultdict(list)

    def facets(name, points, slot):
        """Flat shading on the partition, the reveals and the leaf bevels."""
        p = np.asarray(points, dtype=float).reshape(-1, 3, 3)
        edge = p[:, 1] - p[:, 0]
        normal = np.cross(edge, p[:, 2]-p[:, 0])
        area = np.linalg.norm(normal, axis=1)
        if np.any(area < 1.e-10):
            raise ValueError('Degenerate cabin door triangle')
        result = np.zeros((*p.shape[:2], 15), dtype='<f4')
        result[:, :, :3] = p
        result[:, :, 3:6] = (normal / area[:, None])[:, None]
        result[:, :, 6:9] = (edge / np.linalg.norm(edge, axis=1)[:, None])[:, None]
        result[:, :, 9] = 1.
        result[:, :, 10:12] = result[:, :, 12:14] = p[:, :, (0, 2)]
        result[:, :, 14] = slot
        added[materials.index(name)].append(result)

    def at(path, y):
        return np.column_stack((path[:, 0], np.full(len(path), y), path[:, 1]))

    def strip(name, a, b, slot=0):
        facets(name, np.concatenate((np.stack((a[:-1], a[1:], b[1:]), axis=1),
                                     np.stack((a[:-1], b[1:], b[:-1]), axis=1))), slot)

    # Replace just the coplanar caps. The same reveal cuts through both
    # the 3.35 m cabin wall and the narrower 1.24 m airlock wall.
    half = np.vstack(((.400, FLOOR), shoulder(.140)))
    opening = np.concatenate((half, half[::-1]*(-1, 1)))
    for y, depth in ((FRONT, -.294), (REAR, -.2725)):
        wall = (material == materials.index('NAV_Habillage_Gris')) & (np.abs(xyz[:, :, 1]-y) < 1.e-6).all(1)
        outer = vertex[wall_perimeter(faces[wall]), :3][:, (0, 2)]
        if y == REAR:
            outer = outer[::-1]
        plane = np.vstack((outer, opening))
        rings = [list(range(len(outer))), list(range(len(outer), len(plane)))]
        _, _, cells, ids, _, regions = delaunay_2d_cdt(plane.tolist(), [], rings, 1, 1.e-7)
        if any(len(group) != 1 for group in ids):
            raise ValueError('Intersecting door constraints')
        wall_cells = [cell for cell, owners in zip(cells, regions) if owners == [0]]
        cap = at(plane[np.ravel(ids)], y)[wall_cells]
        normals = np.cross(cap[:, 1]-cap[:, 0], cap[:, 2]-cap[:, 0])[:, 1]
        flip = normals*(y-CENTRE) < 0
        cap[flip] = cap[flip, ::-1]
        # A dropped constraint can silently fill the aperture again.
        original = xyz[wall].astype(float)
        area = np.cross(original[:, 1]-original[:, 0], original[:, 2]-original[:, 0])[:, 1]
        x, z = opening.T
        removed = np.abs(area).sum() - np.abs(normals).sum()
        if abs(removed - np.sum(x*np.roll(z, -1) - z*np.roll(x, -1))) > 1.e-6:
            raise ValueError('Incorrect cabin door aperture area')
        facets('NAV_Habillage_Gris', cap, 0)
        keep[wall] = False
        # The return lips stop on either side of the leaf track.
        strip('NAV_Habillage_Graphite', at(opening, min(depth, y)), at(opening, max(depth, y)))

    # A continuous track closes the view into the pocket along the sill,
    # head and ends. Leave one millimetre clear of the moving bottom edge.
    track = np.array([(.826, FLOOR+.001), (.826, .604), (-.826, .604),
                      (-.826, FLOOR+.001), (.826, FLOOR+.001)])
    strip('NAV_Caoutchouc', at(track, -.294), at(track, -.2725))

    # Reuse the two faces of the reviewed ship fittings. The old door is a
    # pair of thin decorative plates, with the pull proud by 54.5 mm. Set
    # each gasket, window, pull and kick plate into the moving skin instead.
    in_frame = ((np.abs(xyz[:, :, 0]) <= .401) & (np.abs(xyz[:, :, 1]+.28) < .092)
                & (xyz[:, :, 2] < .590) & (xyz[:, :, 2] > -1.25)).all(1)

    def extract(name, region, expected):
        mask = in_frame & (material == materials.index(name)) & region
        if mask.sum() != expected or not keep[mask].all():
            raise ValueError('V9 cabin fitting changed: '+name)
        keep[mask] = False
        return vertex[faces[mask]].copy()

    extract('NAV_Habillage_Porte', True, 416)
    top = xyz[:, :, 2].max(axis=1)
    window = extract('NAV_Hublot', True, 560)
    bezel = extract('NAV_Metal_Sombre', (np.abs(xyz[:, :, 0]) < .1).all(1), 560)
    pull = extract('NAV_Metal_Champagne', top > -.5, 408)
    plate = extract('NAV_Metal_Sombre', (xyz[:, :, 0] > .25).all(1) & (top > -.5), 376)
    kick = extract('NAV_Metal_Champagne', top < -1., 368)
    for sign, slot in LEAVES:
        # A rounded panel with a full return edge. Both centre seals meet
        # at X=0. The closing edge is visible from the passage when ajar.
        def profile(inset, y):
            r = .150-inset
            base = FLOOR+.002+inset
            path = np.vstack(((inset, base), (.260+r, base), shoulder(r), (inset, .450+r)))
            return at(path*(sign, 1), y)

        rim = [profile(inset, CENTRE+dy) for inset, dy in
               ((.003, -.0065), (0., -.004), (0., .004), (.003, .0065))]
        for i in (0, 3):
            loop = rim[i]
            cells = np.array(tessellate_polygon([loop[:, (0, 2)].tolist()]))
            cap = loop[cells]
            y = np.cross(cap[:, 1]-cap[:, 0], cap[:, 2]-cap[:, 0])[:, 1]
            flip = y*(i-1) < 0
            cap[flip] = cap[flip, ::-1]
            facets('NAV_Habillage_Porte', cap, slot)
        for a, b in zip(rim, rim[1:]):
            if sign > 0:
                a, b = b, a
            strip('NAV_Habillage_Graphite', np.vstack((a, a[0])), np.vstack((b, b[0])), slot)

        def fitting(name, source, x, scale, depth, offset=0.):
            p = source.astype(float)
            # Map the original cabin and airlock fixtures towards the two
            # new faces. Apply the inverse transpose to their normals.
            p[:, :, 0] = sign*x + scale*(p[:, :, 0]-offset)
            dy = p[:, :, 1]+.28
            p[:, :, 1] = CENTRE + np.sign(dy)*(.0065+(np.abs(dy)-.032)*depth)
            factors = np.array((scale, depth, 1.))
            for vec, weights in ((p[:, :, 3:6], 1./factors), (p[:, :, 6:9], factors)):
                vec *= weights
                vec /= np.linalg.norm(vec, axis=2, keepdims=True)
            p[:, :, 14] = slot
            added[materials.index(name)].append(p.astype('<f4'))

        fitting('NAV_Hublot', window, .204, 1., .38)
        fitting('NAV_Metal_Sombre', bezel, .204, 1., .38)
        fitting('NAV_Metal_Sombre', plate, .055, 1., .20, .310)
        fitting('NAV_Metal_Champagne', pull, .055, 1., .055, .310)
        fitting('NAV_Metal_Champagne', kick, .204, .49, .45)

    chunks = [vertex]
    result = []
    first, base = 0, len(vertex)
    for draw in draws:
        start, size, mat = draw
        span = slice(start//3, (start+size)//3)
        result.append(faces[span][keep[span]].ravel())
        count = result[-1].size
        for extra in added.pop(mat, []):
            points, remap = np.unique(extra.reshape(-1, 15), axis=0, return_inverse=True)
            chunks.append(points)
            result.append(remap.ravel()+base)
            base += len(points)
            count += remap.size
        draw[:] = [first, count, mat]
        first += count
    if added:
        raise ValueError('Unbound cabin surface')
    used, dense = np.unique(np.concatenate(result), return_inverse=True)
    return np.vstack(chunks)[used], dense.astype('<u4')
