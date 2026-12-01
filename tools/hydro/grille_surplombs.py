"""Numerical witness for the body's render lattice, its LOD blend and its three-layer column."""

import numpy as np

import cp
from surplombs import crossings, frame, surface, unit


def chart_level(xy, axis, sign, pitch, executable):
    """Reconstruct the native five-component node on the absolute lattice."""
    uv = xy / pitch
    corners = np.floor(uv).astype(np.int64)
    frac = uv - corners
    low, high = corners.min(axis=0), corners.max(axis=0) + 1
    x, y = np.meshgrid(np.arange(low[0], high[0]+1), np.arange(low[1], high[1]+1))
    vertices = np.empty((x.size, 3))
    vertices[:, axis] = sign*cp.R
    vertices[:, (axis+1) % 3] = x.ravel()*pitch
    vertices[:, (axis+2) % 3] = y.ravel()*pitch
    points = unit(vertices)
    base, envelope = surface(points, executable, envelope=True)
    heights = np.linalg.norm(base, axis=1)-cp.R
    shift = 2.4*cp.gradient_noise(points*(cp.R/32.), cp._rseed(8), True)
    nodes = np.column_stack((envelope-base, heights, shift)).reshape(*x.shape, 5)
    i, j = (corners-low).T
    s, t = frac[:, :1], frac[:, 1:]
    return (1-t)*((1-s)*nodes[j, i]+s*nodes[j, i+1]) + t*((1-s)*nodes[j+1, i]+s*nodes[j+1, i+1])


def check_approach(up, executable):
    east, north, _ = frame(up)
    basis = np.stack((east, north, up))
    axis = int(np.argmax(abs(up)))
    sign = np.sign(up[axis])

    def chart(p):
        return p[:, [(axis+1) % 3, (axis+2) % 3]] * cp.R / (sign*p[:, axis:axis+1])

    samples = np.arange(-2.75, 2.751, .05)
    x, y = np.meshgrid(samples, samples)
    points = unit(cp.R*up + east*x.ravel()[:, None] + north*y.ravel()[:, None])
    coords = chart(points)
    ids = np.arange(x.size).reshape(x.shape)
    a, b, c, d = ids[:-1, :-1], ids[:-1, 1:], ids[1:, :-1], ids[1:, 1:]
    triangles = np.stack((np.stack((a, b, c), -1), np.stack((d, c, b), -1)), 2).reshape(-1, 3)
    levels = np.array([chart_level(coords, axis, sign, .0625*2**level, executable) for level in range(8)])
    for sign_of_travel in (-1, 1):
        for distance in (4, 8, 16, 24, 40, 64, 88, 100, 130, 160):
            observer = unit(up + sign_of_travel*east*(distance/cp.R))
            window = np.max(abs(coords-chart(observer[None, :])), axis=1)/4.
            level = np.minimum(7, np.floor(np.log2(np.maximum(1., window/.55))).astype(int))
            weight = cp._smooth(.55, .95, window/2**level)[:, None]
            i = np.arange(len(points))
            node = (1-weight)*levels[level, i] + weight*levels[np.minimum(7, level+1), i]
            height, shift = node[:, 3], node[:, 4]
            phase = np.mod((height-shift)/8., 1.)
            soft = cp._smooth(.13, .40, phase)*(1.-cp._smooth(.58, .72, phase))
            fade = 1.-cp._smooth(100., 180., distance)
            moved = (cp.R+height[:, None])*points + (soft*fade)[:, None]*node[:, :3]
            hits = crossings((((moved-cp.R*up) @ basis.T)[triangles]), np.zeros(3), np.array([0., 0., 1.]))
            if distance <= 100:
                assert [np.sign(hit[1]) for hit in hits] == [1, -1, 1], "The same hollow must exist before approach."
            print(f"  tracking {sign_of_travel*distance:+d} m, ray crossings {[round(float(h[0]), 3) for h in hits]}", flush=True)
