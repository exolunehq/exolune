"""Check the packed V9 armrest, cabin door and deployed stair without launching the game."""
from pathlib import Path
import struct
import sys

import numpy as np


def transform(key):
    x, y, z, w = key[3:]
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w), key[0]],
                     [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w), key[1]],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y), key[2]],
                     [0, 0, 0, 1]])


def deploy(packet):
    data = packet.read_bytes()
    tag, version, nv, ni, nd, nm, nt = struct.unpack_from('<4s6I', data)
    assert (tag, version) == (b'VSX1', 4)
    vertices = np.frombuffer(data, '<15f', nv, 28)
    faces = np.frombuffer(data, '<u4', ni, 28 + nv*60).reshape(-1, 3)
    offset = 28 + nv*60 + ni*4 + nd*12 + nm*96
    for _ in range(nt):
        offset += 8 + struct.unpack_from('<I', data, offset+4)[0]
    assert struct.unpack_from('<I', data, offset)[0] == 2
    offset += 52
    assert struct.unpack_from('<4sI', data, offset) == (b'ANI1', 4)
    offset += 8
    points = vertices[:, :3].astype(float)
    slots = vertices[:, 14]
    assert not np.ptp(slots[faces], axis=1).any(), 'Triangle spans two rigid frames'
    assert (slots == 95).sum() == 847, 'Unexpected number of moving armrest vertices'
    for channel in range(4):
        count, samples, fps = struct.unpack_from('<3I', data, offset)
        offset += 12
        for _ in range(count):
            slot, = struct.unpack_from('<I', data, offset)
            keys = np.frombuffer(data, '<7f', samples+1, offset+4).astype(float)
            offset += 32 + 28*samples
            assert slot not in (93, 94, 95), 'Clip uses a cabin pose slot'
            if channel == 3:  # Trappe_Arriere, open endpoint relative to the bind key
                move = transform(keys[-1]) @ np.linalg.inv(transform(keys[0]))
                points[slots == slot] = points[slots == slot] @ move[:3, :3].T + move[:3, 3]
    # The runtime detects articulated cabin parts through the SUP2 records.
    offset += 2*64  # main exhausts
    tag, count = struct.unpack_from('<4sI', data, offset)
    assert tag == b'RCS1'
    offset += 8 + count*32
    assert data[offset:offset+4] == b'AER1'
    offset += 4 + 2*32 + 2*12  # elevons and split fin links
    tag, count = struct.unpack_from('<4sI', data, offset)
    assert tag == b'SUP2'
    offset += 8
    supports = set()
    for _ in range(count):
        slot, size = struct.unpack_from('<2I', data, offset)
        assert size and slot not in supports
        supports.add(slot)
        offset += 8 + size*12
    assert supports == set(np.unique(slots)), 'Missing or unbound rigid support'
    return points[faces], slots[faces[:, 0]]


def rays(mesh, vertical):
    """Intersect triangles from both sides along Y (door) or Z (stair)."""
    u, v, w = (0, 1, 2) if vertical else (0, 2, 1)
    lo, hi = mesh.min(axis=1), mesh.max(axis=1)
    a = mesh[:, 0]
    b, c = mesh[:, 1]-a, mesh[:, 2]-a
    den = b[:, u]*c[:, v] - b[:, v]*c[:, u]

    def hits(x, y):
        j = np.flatnonzero((lo[:, u] <= x) & (hi[:, u] >= x) & (lo[:, v] <= y)
                           & (hi[:, v] >= y) & (np.abs(den) > 1.e-12))
        dx, dy = x-a[j, u], y-a[j, v]
        s = (dx*c[j, v]-dy*c[j, u])/den[j]
        t = (dy*b[j, u]-dx*b[j, v])/den[j]
        within = (s >= -1.e-7) & (t >= -1.e-7) & (s+t <= 1.+1.e-7)
        return j[within], (a[j, w]+s*b[j, w]+t*c[j, w])[within]

    return hits


def check_armrest(mesh, slots):
    """Sweep the real port assembly across the full throttle travel."""
    arm, lever = mesh[slots == 95], mesh[slots == 2]
    assert (len(arm), len(lever)) == (1344, 284), 'Expected the reviewed pilot armrest and throttle'
    # V9Armrest.h, metric ship axes. The input rotates within the carrier.
    pivot = np.array([.292, -3.974, -.970])
    cant = np.deg2rad(2.5)
    axis = np.array([np.cos(cant), -np.sin(cant), 0.])

    def rotate(part, point, direction, angle):
        q = part - point
        c, s = np.cos(angle), np.sin(angle)
        return point + c*q + s*np.cross(direction, q) + (1.-c)*(q @ direction)[..., None]*direction

    pod = np.array([.292, -4.440, -.732])
    assembly = np.vstack([arm] + [rotate(lever, pod, np.array([1., 0., 0.]), angle)
                                  for angle in (-.32, 0., .32)])
    # Enclose each throttle triangle between stops in the projected
    # intervals of its chords plus the sagitta of a .32 radian arc.
    bow = np.linalg.norm(lever-pod, axis=2).max()*(1.-np.cos(.16))
    low, high = np.array([.22, -4.58, -1.05]), np.array([.39, -3.73, -.31])
    near = (mesh.max(axis=1) > low).all(axis=1) & (mesh.min(axis=1) < high).all(axis=1)
    fixed = mesh[near & (slots == 0)]
    # Only the spindle and the cap are intended to meet the moving beam.
    bearing = (fixed[:, :, 0].min(axis=1) > .256)
    bearing &= np.linalg.norm(fixed[:, :, 1:]-pivot[1:], axis=2).max(axis=1) < .051
    assert bearing.sum() == 420, 'Unexpected armrest hinge'
    # The oblique axis separates the bevel of the pod from the bolster.
    axes = np.array([[1., 0., 0.], [0., 1., 0.], [0., 0., 1.], [4., -1., 1.]])
    axes /= np.linalg.norm(axes, axis=1, keepdims=True)
    static = fixed[~bearing] @ axes.T
    lo, hi = static.min(axis=1), static.max(axis=1)
    # Pad the interval by at least the maximum travel to the nearest
    # sample, covering the whole swing between consecutive hinge positions.
    margin = .0015
    assert np.linalg.norm(assembly-pivot, axis=2).max()*np.deg2rad(.125) < margin
    for angle in np.linspace(0., -63., 253):
        live = rotate(assembly, pivot, axis, np.deg2rad(angle))
        assert (live > low+margin+bow).all() and (live < high-margin-bow).all()
        projected = live @ axes.T
        a, b = projected.min(axis=1)-margin, projected.max(axis=1)+margin
        a = np.vstack((a[:len(arm)], a[len(arm):].reshape(3, -1, 4).min(axis=0)-bow))
        b = np.vstack((b[:len(arm)], b[len(arm):].reshape(3, -1, 4).max(axis=0)+bow))
        candidates = ((hi >= a.min(axis=0)) & (lo <= b.max(axis=0))).all(axis=1)
        if candidates.any():
            u, v = lo[candidates], hi[candidates]
            take = ((b >= u.min(axis=0)) & (a <= v.max(axis=0))).all(axis=1)
            overlap = (b[take, None] >= u) & (a[take, None] <= v)
            assert not overlap.all(axis=2).any(), f'Armrest obstruction at {angle:g} degrees'
    assert a[:, 1].min() > -4.05, 'Pilot hip path obstructed'
    print('Armrest: 63 degree lift clears the seat and the approach at all throttle settings.')


def check_door(mesh, slots):
    local = (mesh[:, :, 1].min(1) < -.15) & (mesh[:, :, 1].max(1) > -.41)
    local &= (mesh[:, :, 0].min(1) < .95) & (mesh[:, :, 0].max(1) > -.95)
    mesh, slots = mesh[local], slots[local]
    static = mesh[slots == 0]
    # Include two oblique axes to separate the sloping roof from the track.
    axes = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [.5, 0, 1], [-.5, 0, 1]])
    fixed = static @ axes.T
    for slot, distance in ((93, -.412), (94, .412)):
        leaf = mesh[slots == slot]
        assert len(leaf), f'Missing moving leaf {slot}'
        swept = np.vstack((leaf, leaf + [distance, 0, 0])) @ axes.T
        overlap = ((fixed.max(1) >= swept.min((0, 1))) & (fixed.min(1) <= swept.max((0, 1))))
        assert not overlap.all(1).any(), f'Obstruction in pocket {slot}'
    for opening in np.linspace(0., 1., 5):
        live = mesh.copy()
        live[slots == 93, :, 0] -= .412*opening
        live[slots == 94, :, 0] += .412*opening
        hits = rays(live, False)
        for z in (-1.229, -1.12, -.36, -.02, .26, .45, .5, .55, .58, .588, .605):
            for x in np.linspace(-.46, .46, 93):
                radius = np.hypot(max(0., abs(x)-.260), max(0., z-.450))
                if abs(radius-.140) < .0005:
                    continue  # faceted corner boundary
                clear = radius < .140 and abs(x) < .412*opening
                _, intersections = hits(x, z)
                blocked = ((intersections > -.41) & (intersections < -.15)).any()
                assert clear != blocked, (opening, x, z, intersections)
    print('Door: two unobstructed pockets and five opening positions.')


def check_stair(mesh, slots):
    local = (mesh[:, :, 1].min(1) < 6.3) & (mesh[:, :, 1].max(1) > 3.5)
    local &= (mesh[:, :, 0].min(1) < .27) & (mesh[:, :, 0].max(1) > -.27)
    hits = rays(mesh[local], True)
    ids = slots[local]
    free = np.inf
    for x in np.linspace(-.26, .26, 7):
        for y in np.linspace(3.56, 5.70, 111):
            j, z = hits(x, y)
            tread = z[ids[j] == 89].max()
            ceiling = z[(ids[j] == 0) & (z > tread)].min()
            free = min(free, ceiling-tread)
    assert free > 1.80, f'Blocked airstair at {free:.3f} m'
    print(f'Stair: {free:.3f} m minimum sampled headroom over the central 52 cm.')


if __name__ == '__main__':
    default = Path(__file__).resolve().parents[1] / 'navette/vaisseau.vsx'
    surface, labels = deploy(Path(sys.argv[1]) if len(sys.argv) > 1 else default)
    check_armrest(surface, labels)
    check_door(surface, labels)
    check_stair(surface, labels)
