"""Radial intersections and contact on a rock bed cut into Exolune's physical terrain."""

import argparse
import io
from pathlib import Path
import subprocess

import numpy as np

import cp


# Seed-zero witnesses selected on the existing inland and cold-coast review routes.
# No coordinate or site identifier enters the surface function.
SITES = {
    "inland": (-8.150820534, 126.173059900),
    "coast": (-46.984953066, -32.983123306),
}
RELIEF_CELL = 0.125
NORMAL_BASELINE = 2.0
MAX_RETREAT = 2.2


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def frame(direction):
    east = np.stack((-direction[..., 2], np.zeros(direction.shape[:-1]), direction[..., 0]), axis=-1)
    east = unit(np.where(np.linalg.norm(east, axis=-1, keepdims=True) > 1e-8, east, [0., 0., 1.]))
    return east, np.cross(east, direction), direction


def directions(latitude, longitude):
    lat, lon = np.radians([latitude, longitude])
    return np.array([np.cos(lat)*np.cos(lon), np.sin(lat), np.cos(lat)*np.sin(lon)])


def read_heights(cell, points, extra=False):
    """Bound the memory used by the CPU port of the physical relief."""
    result = []
    for i in range(0, len(points), 2048):
        terrain = cp.elevation(cp.Ctx(cell), points[i:i+2048], extra=extra)
        if extra:
            result.append(np.stack((terrain["elev"], terrain["water_level"], terrain["water_depth"],
                                    terrain["water_coverage"], terrain["river_bank"]), axis=1))
        else:
            result.append(terrain)
    return np.concatenate(result)


def surface(points, executable, envelope=False):
    """Return the unchanged substrate and its single, continuously deformed sheet in planet coordinates."""
    east, north, up = frame(points)
    height, stage, depth, wet, bank = read_heights(RELIEF_CELL, points, True).T
    base = (cp.R + height[:, None])*up
    selected = (height > 2.) & (depth <= 0.) & (wet <= 0.) & (bank < 1.)
    moved = base.copy()
    if not np.any(selected):
        return base, moved
    p, e, n, h = up[selected], east[selected], north[selected], height[selected]
    step = NORMAL_BASELINE
    # All samples use planet-fixed directions and a physical support independent of the drawing grid.
    parent = read_heights(step, p)
    samples = []
    for axis in (e, n, (e+n)/np.sqrt(2.)):
        minus = read_heights(step, unit(p - axis*(step/cp.R)))
        plus = read_heights(step, unit(p + axis*(step/cp.R)))
        samples.append(((plus-minus)/(2.*step), (plus+minus-2.*parent)/(step*step)))
    gx, xx = samples[0]
    gy, yy = samples[1]
    xy = samples[2][1] - 0.5*(xx+yy)
    slope = np.hypot(gx, gy)
    normal = unit(p - gx[:, None]*e - gy[:, None]*n)
    curvature = np.sqrt(xx*xx + 2.*xy*xy + yy*yy) / np.sqrt(1.+slope*slope)
    fold = cp.gradient_noise(p*(cp.R/32.), cp._rseed(8), True)
    joint = cp.gradient_noise(p*(cp.R/12.), cp._rseed(8)+1, True)
    stream = io.StringIO()
    np.savetxt(stream, np.column_stack((h, stage[selected], bank[selected], slope, curvature, fold, joint)), fmt="%.12g")
    mode = "--rock-bed-envelope" if envelope else "--rock-bed"
    run = subprocess.run([executable, mode], input=stream.getvalue(), capture_output=True, text=True, check=True)
    retreat = np.fromstring(run.stdout, sep=" ")
    assert retreat.shape == h.shape and np.all((retreat >= 0.) & (retreat <= MAX_RETREAT+1e-6))
    moved[selected] -= retreat[:, None]*normal
    return base, moved


def patch(lat, lon, step, executable, radius=5., shift=(0., 0.)):
    up = directions(lat, lon)
    basis = np.stack(frame(up))
    axis = np.arange(-int(round(radius/step)), int(round(radius/step))+1)*step
    x, y = np.meshgrid(axis+shift[0], axis+shift[1])
    points = unit(cp.R*up + x.ravel()[:, None]*basis[0] + y.ravel()[:, None]*basis[1])
    base, moved = surface(points, executable)
    ids = np.arange(len(points), dtype=np.int32).reshape(x.shape)
    a, b, c, d = ids[:-1, :-1], ids[:-1, 1:], ids[1:, :-1], ids[1:, 1:]
    indices = np.stack((np.stack((a, b, c), axis=-1), np.stack((d, c, b), axis=-1)), axis=2).reshape(-1, 3)
    origin = cp.R*up
    return basis, (base-origin) @ basis.T, (moved-origin) @ basis.T, indices


def flight_diagonal(size):
    """The p,q,s / p,s,r diagonal drawn by FlightGround."""
    ids = np.arange(size*size, dtype=np.int32).reshape(size, size)
    p, q, r, s = ids[:-1, :-1], ids[:-1, 1:], ids[1:, :-1], ids[1:, 1:]
    return np.stack((np.stack((p, q, s), axis=-1), np.stack((p, s, r), axis=-1)), axis=2).reshape(-1, 3)


def coastal_rim_steps(direction, executable):
    """Measure neighbouring source displacements and the two native review footprints at the lip."""
    lat, lon = np.degrees(np.arcsin(direction[1])), np.degrees(np.arctan2(direction[2], direction[0]))
    basis, base, moved, _ = patch(lat, lon, RELIEF_CELL, executable, radius=3.)
    size = int(round(np.sqrt(len(base))))
    ids = np.arange(len(base)).reshape(size, size)
    left = np.r_[ids[:-1, :].ravel(), ids[:, :-1].ravel()]
    right = np.r_[ids[1:, :].ravel(), ids[:, 1:].ravel()]
    offsets = moved - base
    travels = np.linalg.norm(offsets, axis=1)
    changes = np.linalg.norm(offsets[right] - offsets[left], axis=1)
    worst = np.argmax(changes)
    pair = [left[worst], right[worst]]
    source = base + [0., 0., cp.R]
    points = unit(source) @ basis
    heights = np.linalg.norm(source, axis=1) - cp.R
    print(f"  Coastal 6 m patch: p95 displacement step {np.percentile(changes[changes > 0], 95):.3f} m, "
          f"maximum {changes[worst]:.3f} m. Its source heights {heights[pair].round(3)} m, "
          f"retreats {travels[pair].round(3)} m.", flush=True)
    # The two first native photographs measured face half-widths of 8.4 and 15.9 m for 192 cells.
    for half_width in (8.4, 15.9):
        cell = 2. * half_width / 192.
        ordinary = read_heights(cell, points)
        print(f"  Native pitch {cell:.5f} m: maximum ordinary/canonical height difference "
              f"{np.max(abs(ordinary[travels > 0] - heights[travels > 0])):.4f} m on moved vertices.", flush=True)


def crossings(triangles, origin, direction):
    """Oriented crossings along an arbitrary ray; coalesce shared-edge hits."""
    a = triangles[:, 0]
    e1, e2 = triangles[:, 1]-a, triangles[:, 2]-a
    normal = np.cross(e1, e2)
    det = normal @ direction
    valid = np.abs(det) > 1e-10
    divisor = np.where(valid, det, 1.)
    rel = origin-a
    t = -np.sum(rel*normal, axis=1)/divisor
    ray_cross = np.cross(rel, direction)
    u, v = -(ray_cross*e2).sum(axis=1)/divisor, (ray_cross*e1).sum(axis=1)/divisor
    valid &= (t >= 0.) & (u >= -1e-8) & (v >= -1e-8) & (u+v <= 1.+1e-8)
    hits = sorted((t[i], i) for i in np.flatnonzero(valid))
    result = []
    for t, i in hits:
        if not result or t-result[-1][0] > 1e-5:
            result.append((t, float(det[i]/np.linalg.norm(normal[i])), i))
    return result


def radial(point):
    centre = np.array([0., 0., -cp.R])
    direction = unit(point-centre)
    return centre + cp.R*direction, direction


def find_column(baseline, triangles):
    face = np.cross(triangles[:, 1]-triangles[:, 0], triangles[:, 2]-triangles[:, 0])
    centres = triangles.mean(axis=1)
    limits = np.max(np.abs(baseline[:, :, :2]), axis=(0, 1))-MAX_RETREAT
    inside = np.all(np.abs(centres[:, :2]) < limits, axis=1)
    candidates = np.flatnonzero(inside & (face[:, 2] < -0.02*np.linalg.norm(face, axis=1)))
    best, best_margin = None, 0.
    for i in candidates[::max(1, len(candidates)//100)]:
        origin, direction = radial(centres[i])
        hits = crossings(triangles, origin, direction)
        if len(hits) != 3 or [np.sign(h[1]) for h in hits] != [1, -1, 1]:
            continue
        margin = min(hits[1][0]-hits[0][0], hits[2][0]-hits[1][0])
        if margin > best_margin and len(crossings(baseline, origin, direction)) == 1:
            best, best_margin = (origin, direction, hits), margin
    if best is None:
        raise ValueError("No interior column crosses a floor, a ceiling and a top in this patch.")
    return best


def native_sweeps(executable, relative, queries, radius):
    stream = io.StringIO()
    print(len(relative), len(queries), file=stream)
    np.savetxt(stream, relative.reshape(-1, 9), fmt="%.9g")
    for centre, motion in queries:
        print(*centre, *motion, radius, file=stream)
    run = subprocess.run([executable, "--mesh-sweeps"], input=stream.getvalue(), capture_output=True,
                         text=True, check=True)
    rows = np.loadtxt(io.StringIO(run.stdout), ndmin=2)
    assert rows.shape == (len(queries), 5), "The native solver must answer each sweep."
    return rows


def contact_sweeps(executable, triangles, origin, direction, hits):
    """Send the drawn triangles to FlightSweep.hlsli, using the free camera's native 25 cm radius."""
    floor, ceiling, top = (hit[0] for hit in hits)
    root = origin + floor*direction
    relative = triangles - root
    gap = ceiling-floor
    start = direction*(0.5*gap)
    radius = 0.25
    queries = [(start, gap*direction), (start, -gap*direction),
               ((top-floor+2.)*direction, -3.*direction)]
    rows = native_sweeps(executable, relative, queries, radius)
    result = []
    for (centre, motion), row, sign in zip(queries, rows, (-1, 1, 1)):
        fraction, index = row[0], int(row[4])
        normal = row[1:4]
        assert 0. < fraction < 1. and 0 <= index < len(relative), "The sphere must start free and stop before the endpoint."
        assert np.dot(normal, direction)*sign > 0.05 and np.dot(normal, motion) < 0.
        # The geometric support point lies on the reported face, edge or vertex.
        stopped = centre + fraction*motion
        point = stopped-radius*normal
        a, b, c = relative[index]
        basis = np.stack([b-a, c-a], axis=1)
        weights, *_ = np.linalg.lstsq(basis, point-a, rcond=None)
        assert np.linalg.norm(basis@weights-(point-a)) < 4e-5 and min(*weights, 1.-sum(weights)) > -2e-4
        result.append((float(np.dot(stopped, direction)+floor), float(normal @ direction)))
    return result


def check_rendered_contact(direction, executable):
    """Compare a shifted 4 cm drawn grid with the 12.5 cm contact grid on one physical column."""
    lat, lon = np.degrees(np.arcsin(direction[1])), np.degrees(np.arctan2(direction[2], direction[0]))
    origin, up = np.zeros(3), np.array([0., 0., 1.])
    results = []
    for pitch, shift in ((RELIEF_CELL, (.053, -.041)), (.04, (.013, -.019))):
        _, _, moved, faces = patch(lat, lon, pitch, executable, radius=3., shift=shift)
        triangles = moved[faces]
        hits = crossings(triangles, origin, up)
        assert [np.sign(hit[1]) for hit in hits] == [1, -1, 1], "Both grids must keep the roof and the hollow."
        bounds = contact_sweeps(executable, triangles, origin, up, hits)
        results.append(np.array(([row[0] for row in hits], [row[0] for row in bounds])))
    ray, sphere = abs(results[1] - results[0])
    print(f"  12.5/4 cm crossing changes (floor/ceiling/roof) {ray.round(3)} m; "
          f"camera contact changes (ceiling/floor/top) {sphere.round(3)} m.", flush=True)


def lateral_access(executable, base, triangles, origin, up, hits, accessible):
    """Sweep a sphere into and out of the recess from an exterior, single-layer column."""
    interior = origin+.5*(accessible[0]+accessible[1])*up
    a, b, c = triangles[hits[1][2]]
    n = unit(np.cross(b-a, c-a))
    front = unit(n-up*(n@up))
    side = np.cross(up, front)
    xymin = base[:, :, :2].min(axis=(0, 1))+.35
    xymax = base[:, :, :2].max(axis=(0, 1))-.35
    candidates = []
    for distance in (3., 2., 1.25):
        for angle in (0., .5, -.5, 1., -1.):
            for rise in (0., -.25, .25):
                motion = distance*(front*np.cos(angle)+side*np.sin(angle)+up*rise)
                eye = interior+motion
                if np.any(eye[:2]<xymin) or np.any(eye[:2]>xymax):
                    continue
                land = crossings(base, eye, -up)
                if not land or land[0][0]*abs(land[0][1])<.5:
                    continue
                start, v = radial(eye)
                outside = crossings(triangles, start, v)
                if len(outside)==1 and (eye-start)@v>outside[0][0]+.25:
                    candidates.append(motion)
    assert candidates, "The recess must open onto a one-layer exterior column."
    queries = [(np.zeros(3), v) for v in candidates]+[(v, -v) for v in candidates]
    rows = native_sweeps(executable, triangles-interior, queries, .25)
    outward, inward = np.split(rows[:, 0], 2)
    clear = np.flatnonzero((outward>1.) & (inward>1.))
    assert len(clear)>0, "A genuine continuous approach and retreat must clear the same drawn triangles."
    return np.linalg.norm(candidates[clear[0]])


def check_recovery(executable, triangles, origin, direction, hits, sweeps):
    """Check layer recovery independently against exact first-hit sphere sweeps."""
    floor = hits[0][0]
    relative = triangles - (origin + floor*direction)
    ceiling, ground, roof = [item[0]-floor for item in sweeps]
    inside = (ground+ceiling)/2.
    outside = roof+1.
    cases = [(1, inside, inside, inside), (1, inside, ceiling+.06, ceiling-.01),
             (1, inside, ground-.06, ground+.01), (1, outside, roof-.06, roof+.01),
             (1, inside, outside, ceiling-.01), (1, outside, inside, roof+.01),
             (0, 0., inside, inside), (0, 0., (ceiling+roof)/2., roof+.01)]
    stream = io.StringIO()
    np.savetxt(stream, relative.reshape(-1, 9), fmt="%.9g")
    mesh = stream.getvalue()

    def column(radius, queries):
        rows = io.StringIO()
        print(len(triangles), len(queries), file=rows)
        rows.write(mesh)
        print(*direction, radius, file=rows)
        for accepted, previous, requested, _ in queries:
            print(accepted, previous, requested, file=rows)
        run = subprocess.run([executable, "--mesh-column"], input=rows.getvalue(), capture_output=True, text=True, check=True)
        lines = run.stdout.splitlines()
        count = int(lines[0])
        values = np.loadtxt(lines[1:], ndmin=2)
        assert len(values) == count+len(queries)
        return values[:count], values[count:]

    intervals, responses = column(.25, cases)
    assert intervals.shape == (2, 2) and np.isposinf(intervals[-1, 1])
    measured, comparison = [intervals[0, 0], intervals[0, 1], intervals[1, 0]], [ground, ceiling, roof]
    assert np.allclose(measured, comparison, atol=4e-4, rtol=0.), "Shell intervals must agree with independent sweeps."
    assert np.all(responses[:, 0] == 1.) and np.allclose(responses[:, 1], [case[-1] for case in cases], atol=4e-4, rtol=0.)
    # A sphere wider than the radial aperture cannot occupy the recess. A stale
    # accepted centre then fails and a fresh spawn into rock recovers above the roof.
    large, rejected = column((hits[1][0]-floor)/2.+.1, [(1, inside, inside, 0.), (0, 0., inside, 0.)])
    assert np.isposinf(large[-1, 1]) and not np.any((large[:, 1] > 0.) & (large[:, 0] < hits[1][0]-floor)), large
    assert rejected[0, 0] == 0. and rejected[1, 0] == 1. and abs(rejected[1, 1]-large[-1, 0]-.01) < 4e-4
    return intervals[0, 0]+floor, intervals[0, 1]+floor


def verified_site(name, executable):
    lat, lon = SITES[name]
    basis, base, moved, indices = patch(lat, lon, 0.25, executable)
    origin, direction, coarse = find_column(base[indices], moved[indices])
    # Independently rebuild on a finer, displaced lattice, keeping the same planet-fixed physical field.
    basis, base, moved, indices = patch(lat, lon, 0.125, executable, shift=(0.053, -0.041))
    triangles = moved[indices]
    assert len(crossings(base[indices], origin, direction)) == 1
    hits = crossings(triangles, origin, direction)
    assert len(hits) == 3 and [np.sign(h[1]) for h in hits] == [1., -1., 1.]
    error = max(abs(a[0]-b[0]) for a, b in zip(coarse, hits))
    assert error < 0.25, "The radial layers must survive a shifted, twice-finer mesh."
    assert np.max(np.linalg.norm(moved-base, axis=1)) <= MAX_RETREAT + 1e-6
    assert np.min(np.linalg.norm(np.cross(triangles[:, 1]-triangles[:, 0], triangles[:, 2]-triangles[:, 0]), axis=1)) > 1e-5
    sweeps = contact_sweeps(executable, triangles, origin, direction, hits)
    accessible = check_recovery(executable, triangles, origin, direction, hits, sweeps)
    approach = lateral_access(executable, base[indices], triangles, origin, direction, hits, accessible)
    native = moved[flight_diagonal(int(np.sqrt(len(moved))))]
    native_hits = crossings(native, origin, direction)
    assert len(native_hits) == 3 and [np.sign(h[1]) for h in native_hits] == [1, -1, 1]
    native_sweeps = contact_sweeps(executable, native, origin, direction, native_hits)
    check_recovery(executable, native, origin, direction, native_hits, native_sweeps)
    face_error = max(abs(a[0]-b[0]) for a, b in zip(native_hits, hits))
    assert face_error < .22, "The independent flight diagonal must retain all three layers."
    d = direction @ basis
    print(f"{name} {np.degrees(np.arcsin(d[1])):.9f} {np.degrees(np.arctan2(d[2], d[0])):.9f}")
    print("  radial surfaces (m), oriented normal:", [(round(float(h), 3), round(n, 3)) for h, n, _ in hits])
    print("  sphere centre at ceiling, floor and top (m), contact normal:", [(round(h, 3), round(n, 3)) for h, n in sweeps])
    print(f"  free centre interval {accessible[0]:.3f}..{accessible[1]:.3f} m; ceiling, floor, exterior and oversized-body recovery passed")
    print(f"  continuous exterior approach and retreat of the 0.25 m sphere: {approach:.3f} m", flush=True)
    print(f"  largest 0.25/0.125 m surface crossing difference: {error:.3f} m", flush=True)
    print(f"  largest 0.125 m opposite-diagonal surface difference: {face_error:.3f} m", flush=True)
    return basis, base[indices], triangles, origin, direction, hits, sweeps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, help="Directory containing Exolune's native seed-zero terrain tables")
    parser.add_argument("--site", choices=SITES, action="append")
    parser.add_argument("--images", type=Path, help="Write the two local surface views and their section as PNG")
    parser.add_argument("--coast-refinement", action="store_true", help="Compare the 12.5 and 6.25 cm coastal rim under a fixed camera")
    parser.add_argument("--render-contact", action="store_true", help="Compare measured roof and sphere contact at 12.5 and 4 cm")
    parser.add_argument("--approach-grid", action="store_true", help="Ray-test the body-fixed rendering grid as the observer travels from 100 to 4 m")
    native = Path(__file__).resolve().parents[2]/"x64/FlightContactChecks/flight_contact_checks.exe"
    parser.add_argument("--contact", type=Path, default=native, help="Executable built by tools/tests/check_flight_contact.ps1")
    args = parser.parse_args()
    if args.coast_refinement and not args.images:
        parser.error("--coast-refinement requires --images")
    if args.cache:
        for key, filename in (("TECTONIC_CACHE", "tectonique"), ("VOLCANO_CACHE", "volcans"),
                              ("CLIMATE_CACHE", "climat"), ("EROSION_CACHE", "erosion")):
            setattr(cp, key, str(args.cache/(filename+"-{seed}.bin")))
    if args.images:
        args.images.mkdir(parents=True, exist_ok=True)
    if not args.site:
        for control, lat, lon in (("dry flat", -11.04542, 50.06777), ("wet shore", 16.70628, -89.28981)):
            _, base, moved, _ = patch(lat, lon, .5, args.contact, radius=2.)
            assert np.array_equal(base, moved), f"The {control} control must retain its physical surface."
            print(f"  {control} control, 4 m patch: zero displacement", flush=True)
        route = Path(__file__).resolve().parents[1]/"tests/2026-11-30-corniches.txt"
        fields = [line.split("|") for line in route.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")]
        assert len(fields) == 12 and all(len(row) == 3 for row in fields)
        places = [row[1].split() for row in fields]
        assert all("sol-fixe" in place[5:] for place in places)
        poses = np.array([[float(v) for v in place[:5]] for place in places])
        assert np.array_equal(poses[4], poses[5]) and np.array_equal(poses[8], poses[9])
        assert fields[4][2] != fields[5][2] and fields[8][2] != fields[9][2]
        sampled = read_heights(RELIEF_CELL, np.array([directions(p[1], p[2]) for p in poses]), True)
        clearance = poses[:, 0] - np.maximum(0., np.maximum(sampled[:, 0], sampled[:, 1]))
        assert np.all(clearance > .65), "Every review eye must clear the uncut land and water."
        print(f"  12 native route poses, minimum uncut vertical clearance {min(clearance):.3f} m", flush=True)
    for name in args.site or SITES:
        data = verified_site(name, args.contact)
        if args.approach_grid:
            from grille_surplombs import check_approach
            check_approach(data[4] @ data[0], args.contact)
        if args.render_contact:
            check_rendered_contact(data[4] @ data[0], args.contact)
        if args.images:
            from vue_surplombs import make_sheet
            front, low, target = make_sheet(name, data, args.images/(name+".png"), crossings)
            if name == "coast" and args.coast_refinement:
                from vue_surplombs import shore_refinement
                _, _, fine, faces = patch(*SITES[name], .0625, args.contact, shift=(.053, -.041))
                shore_refinement(data[2], fine[faces], front, target, args.images/"coast-resolution.png")
                coastal_rim_steps(data[4] @ data[0], args.contact)
            for kind, eye in (("front", front), ("low", low)):
                local = unit(eye+[0., 0., cp.R])
                planet = local @ data[0]
                east, north, up = frame(planet)
                sight = unit(target-eye) @ data[0]
                latitude, longitude = np.degrees(np.arcsin(planet[1])), np.degrees(np.arctan2(planet[2], planet[0]))
                pitch = -np.degrees(np.arcsin(sight@up))
                heading = np.degrees(np.arctan2(sight@east, sight@north))
                altitude = np.linalg.norm(eye+[0., 0., cp.R])-cp.R
                uncut = read_heights(RELIEF_CELL, planet[None, :], True)[0]
                clearance = altitude-max(uncut[0], uncut[1], 0.)
                assert clearance > .65, "A native review eye must start above the original land and water."
                print(f"  {kind} view | {altitude:.3f} {latitude:.9f} {longitude:.9f} {pitch:.3f} {heading:.3f} | uncut clearance {clearance:.3f} m", flush=True)


if __name__ == "__main__":
    main()
