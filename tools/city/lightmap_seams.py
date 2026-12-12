"""Match the UV1 samples on opposite sides of smooth lightmap seams.

Faces must share mesh topology and corner normals. A sheet that comes close
to another in world space or in the atlas does not qualify for stitching.
"""
import numpy as np


def smooth_seams(mesh, size):
    """Return pairs of aligned chart edges in texel-centre coordinates."""
    mesh.calc_loop_triangles()
    faces = mesh.loop_triangles
    verts = np.empty((len(faces), 3), 'i4')
    loops = np.empty_like(verts)
    materials = np.empty(len(faces), 'i4')
    faces.foreach_get('vertices', verts.ravel())
    faces.foreach_get('loops', loops.ravel())
    faces.foreach_get('material_index', materials)
    uv = np.empty((len(mesh.loops), 2), 'f4')
    mesh.uv_layers['UVLightmap'].data.foreach_get('uv', uv.ravel())
    uv[:, 1] = 1 - uv[:, 1]
    normal = np.empty((len(mesh.loops), 3), 'f4')
    mesh.corner_normals.foreach_get('vector', normal.ravel())

    def sides(triangles):
        return np.stack((triangles, np.roll(triangles, -1, axis=1)), axis=2).reshape(-1, 2)

    # Traverse each edge in increasing vertex order in both charts.
    edges, corners = sides(verts), sides(loops)
    reverse = edges[:, 0] > edges[:, 1]
    edges[reverse] = edges[reverse, ::-1]
    corners[reverse] = corners[reverse, ::-1]
    _, keys, counts = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    keys = keys.ravel()
    valid = np.flatnonzero(counts[keys] == 2)
    pairs = valid[np.argsort(keys[valid])].reshape(-1, 2)
    left, right = pairs.T
    pair = corners[pairs]
    smooth = ((materials[left // 3] == materials[right // 3]) &
              (reverse[left] != reverse[right]) &
              (np.max(np.abs(normal[pair[:, 0]] - normal[pair[:, 1]]), axis=(1, 2)) < .001))
    charts = uv[pair[smooth]] * size - .5
    split = np.max(np.abs(charts[:, 0] - charts[:, 1]), axis=(1, 2)) > .01
    return charts[split]


def _filter(uv, size):
    """Match the native bilinear footprint. Packed charts have an outer gutter."""
    base = np.floor(uv).astype('i4')
    if not np.all((base >= 0) & (base + 1 < size)):
        raise ValueError('UV1 seam lacks an outer texel gutter')
    u, v = (uv - base).T
    i = (base[:, 1] * size + base[:, 0])[:, None]
    weights = np.stack(((1-u)*(1-v), u*(1-v), (1-u)*v, u*v), axis=1)
    return i + np.array((0, 1, size, size+1)), weights


def _constraints(seams, size):
    # At most half a texel between samples on either side. Constrain shared
    # endpoints as well, including vertices where three or more charts meet.
    span = np.linalg.norm(seams[:, :, 1] - seams[:, :, 0], axis=2).max(axis=1)
    steps = np.maximum(1, np.ceil(span * 2)).astype('i4')
    count = steps + 1
    edge = np.repeat(np.arange(len(steps)), count)
    start = np.cumsum(count) - count
    t = ((np.arange(len(edge)) - start[edge]) / steps[edge])[:, None, None]
    uv = (1-t)*seams[edge, :, 0] + t*seams[edge, :, 1]
    a, aw = _filter(uv[:, 0], size)
    b, bw = _filter(uv[:, 1], size)
    pixels, index = np.unique(np.column_stack((a, b)), return_inverse=True)
    return pixels, index.reshape(-1, 8), np.column_stack((aw, -bw))


def stitch(rgba, seams, covered):
    """Reduce seam residuals in sample space. Modify only one filter footprint."""
    if not len(seams):
        return {'edges': 0}
    pixels, rows, coeff = _constraints(seams, len(rgba))
    image = rgba.reshape(-1, 4)
    source = image[pixels].astype('f8') / 255.
    # Chart margins and subtexel islands have no independent irradiance
    # measurement. Reconstruct them from covered samples along the actual
    # surface. A smooth edge correspondence supplies the neighbouring chart
    # even if it is far away in the atlas. Do not spread along a hard edge.
    real = covered.ravel()[pixels]
    absolute = np.abs(coeff)
    valid = real.copy()
    prior = source.copy()
    columns = rows.ravel()
    initial_empty = int((~valid[rows].any(axis=1)).sum())
    # Continue through connected strips of subpixel charts until every
    # reachable sample has a source. The set grows monotonically.
    while True:
        mass = absolute * valid[rows]
        total = mass.sum(axis=1)
        votes = absolute * np.minimum(total, 1)[:, None]
        available = np.bincount(columns, votes.ravel())
        fill = ~valid & (available > .005)
        if not fill.any():
            break
        for k in range(4):
            target = np.sum(mass*prior[rows, k], axis=1) / np.maximum(total, 1.e-10)
            num = np.bincount(columns, (target[:, None]*votes).ravel())
            prior[fill, k] = num[fill]/available[fill]
        valid |= fill

    # Minimise ||D x||² + retention ||x - prior||² for the sparse signed
    # bilinear operator D. Retain the actual bake more strongly than filled
    # margins. Twice the column mass bounds the local curvature.
    x = prior.copy()
    retention = np.where(real, .24, .012)
    step = 1 / (2*np.bincount(columns, absolute.ravel()) + retention)
    for _ in range(40):
        for k in range(4):
            residual = np.sum(x[rows, k] * coeff, axis=1)
            gradient = np.bincount(columns, (coeff * residual[:, None]).ravel())
            change = gradient + retention * (x[:, k] - prior[:, k])
            x[:, k] = np.clip(x[:, k] - step*change, 0., 1.)
    image[pixels] = np.rint(x*255).astype('u1')
    final = image[pixels].astype('f8') / 255.

    def jumps(values):
        return np.mean(np.abs(np.sum(values[rows] * coeff[:, :, None], axis=1)), axis=0).tolist()

    # Use the same nonlinear channel decodes as CityFurnishedLight.
    def decode(values):
        v = values[covered.ravel()[pixels]].copy()
        v[:, 2] = 2.5 * v[:, 2]**2
        v[:, 3] = .22 + .78 * v[:, 3]**2
        return v.sum(axis=0)

    delta = (decode(final) - decode(source)) / max(1, int(covered.sum()))
    return dict(edges=len(seams), samples=len(rows), footprint_texels=len(pixels),
                empty_pairs_before=initial_empty, empty_pairs_after=int((~valid[rows].any(axis=1)).sum()),
                mean_abs_jump_rgba_before=jumps(source), mean_abs_jump_rgba_after=jumps(final),
                covered_mean_delta_ao_sky_lamp_contact=delta.tolist())
