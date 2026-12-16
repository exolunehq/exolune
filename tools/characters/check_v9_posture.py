"""V9 cockpit sightlines under load. Run from the worktree root after a Release build.

python tools/characters/check_v9_posture.py
Uses the station's CPU probe and the final first-person skin. No graphics device.
"""
import itertools
import numpy as np

import check_v9_station as station
from check_v9_station import chr1, length, normalise, require


# Flight projection at the widest speed response, including a wide viewport.
NEAR = .05
TAN_Y = np.tan(np.deg2rad(68.5/2))
TAN_X = TAN_Y * 21/9


def check_body(model, palette, local, faces, cameras):
    _, _, _, _, names, _, pos, original, ids, weights, *_ = model
    labels = np.array([name.removeprefix("mixamorig:") for name in names])
    # Identify the cut from the shadow-only faces. Tailoring remaps indices
    # but retains the original collar positions in bind space.
    dominant = ids[np.arange(len(ids)), weights.argmax(axis=1)]
    excluded = np.isin(labels[dominant], ["Head", "Neck"])
    border = np.unique(original[excluded[original].any(axis=1)])
    border = set(map(tuple, pos[border, :3]))
    ids = local[:, 12:14].copy().view("<u2")
    weights = local[:, 14:18]
    dominant = ids[np.arange(len(ids)), weights.argmax(axis=1)]
    upper = np.isin(labels[dominant], ["Spine2", "LeftShoulder", "RightShoulder", "LeftArm", "RightArm"])
    vertices, remap = np.unique(faces[upper[faces].any(axis=1)], return_inverse=True)
    triangles = remap.reshape(-1, 3)
    points = local[vertices, :3]
    seam = np.array([tuple(p) in border for p in points])
    require(seam.any(), "Cannot locate the owner collar cut")
    skin = (points, ids[vertices], weights[vertices], dominant[vertices])
    closest = np.inf
    for frame, (bones, (eye, forward, up)) in enumerate(zip(palette, cameras)):
        delta = chr1.skin(bones, *skin)-eye
        depth, x, y = delta @ forward, delta @ np.cross(forward, up), delta @ up
        visible = (np.abs(x) <= TAN_X*depth) & (np.abs(y) <= TAN_Y*depth)
        require(not visible[seam].any(), f"Collar cut visible in view {frame}")
        if visible.any():
            closest = min(closest, depth[visible].min())
        # A near-plane crossing can lie between vertices, with all three
        # corners off screen. Reject triangles outside each frustum plane.
        close = triangles[(depth[triangles] <= NEAR).any(axis=1)]
        for plane in (depth-NEAR, TAN_X*depth-x, TAN_X*depth+x, TAN_Y*depth-y, TAN_Y*depth+y):
            close = close[(plane[close] >= 0.).any(axis=1)]
        require(not len(close), f"Shoulder or chest crosses the near plane in view {frame}")
    require(np.isfinite(closest) and closest > NEAR, "Invalid foreground depth")
    return closest


def check_station(tri, slots, cameras, elbows):
    fixed = tri[np.isin(slots, [0, 95]).all(axis=1)]
    lo, hi = fixed.min(axis=1), fixed.max(axis=1)

    def clearance(points, radius):
        zone = (lo < points.max(axis=0)+radius) & (hi > points.min(axis=0)-radius)
        close = fixed[zone.all(axis=1)]
        return min(station.clearance(close, p) for p in points)

    # Include the corners of the near rectangle, even on a rolled camera.
    radius = NEAR*np.sqrt(1+TAN_X**2+TAN_Y**2)
    require(clearance(cameras[:, 0], radius) > radius, "Seat or cabin in the camera near plane")
    for points in elbows:
        require(clearance(points, .045) > .045, "Elbow intersects the bolster on a side glance")


def check_transfer(bank, model, pivots):
    # Include the crossing with the right shoulder high and the look down
    # past the armrest. The controller limits the raw mouse input itself.
    steps = []
    for direction in (1, -1):
        for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1), (-1, 1), (-1, -1)):
            steps.append((direction, 0, 0))
            steps.extend([(0, dx/60, dy/60)]*200)
    held = station.control_state(pivots, 0, 0, 0, -1)
    poses = np.repeat(held[None], len(steps), axis=0)
    _, _, _, bones, cameras, local, faces = station.sample(bank, model, pivots, poses, steps=steps)
    nearest = check_body(model, bones @ model[5], local, faces, cameras)
    print(f"V9 walking eye passed ({len(steps)} views, nearest visible upper body {nearest*1000:.1f} mm).")


def main():
    tri, _, slots, pivots = station.read_station(chr1.ROOT / "assets/vaisseau/navette/vaisseau.vsx")
    bank = chr1.ROOT / "assets/banks/personnages"
    model = next(m for m in chr1.sources(bank) if m[1] == "crew_lead")
    names, ibm = model[4:6]
    # The C++ limiter owns the allowed pitch at each yaw. Exercise both
    # hard stops, intermediate glances, acceleration, braking and bank.
    gaze = itertools.product((-1.72, -1.2, -.4, 0., .4, 1.2, 1.72), (-1.5, -.835, -.63, -.265, 1.3))
    loads = [(0., 0., 0., 0.), (0., 0., .07, 0.), (0., 0., -.07, 0.),
             (.035, -.035, -.07, .05), (-.035, -.035, .07, -.05),
             (.035, .035, .07, -.05), (-.035, .035, -.07, .05)]
    views = [(yaw, pitch, *load) for yaw, pitch in gaze for load in loads]
    controls = itertools.cycle(station.control_states(pivots))
    poses = np.array([next(controls) for _ in views])
    anchors, offsets, hands, matrices, cameras, local, faces = station.sample(bank, model, pivots, poses, views)

    def joint(name):
        return matrices[:, names.index("mixamorig:"+name), :3, 3]

    # At equal gaze, most longitudinal travel must come from the spine.
    eye = cameras[:, 0, 1].reshape(-1, len(loads))
    neck = joint("Neck")[:, 1].reshape(-1, len(loads))
    for i in (1, 2):
        ratio = (neck[:, i]-neck[:, 0]) / (eye[:, i]-eye[:, 0])
        require(((ratio > .5) & (ratio < 1.)).all(), "Eye detached from the chest under load")
    require(length(joint("Hips")-anchors[0]).max() < .001, "Pelvis moved with the gaze")
    for i, side in enumerate(("Left", "Right")):
        wrist = joint(side+"Hand")
        index, pinky = joint(side+"HandIndex1"), joint(side+"HandPinky1")
        reach = normalise(.5*(index+pinky)-wrist)
        inward = (1-2*i)*normalise(np.cross(reach, index-pinky))
        palm = wrist+offsets[0]*reach+offsets[1]*inward
        require(length(palm-hands[:, i, 0]).max() < .001, side+" grip slipped during a glance")
        for part in ("Foot", "ToeBase"):
            points = joint(side+part)
            require(length(points-points[0]).max() < .001, side+" foot slid on the pedal")
    check_station(tri, slots, cameras, (joint("LeftForeArm"), joint("RightForeArm")))
    closest = check_body(model, matrices @ ibm, local, faces, cameras)
    print(f"V9 posture checks passed ({len(views)} views, nearest visible upper body {closest*1000:.1f} mm).")
    check_transfer(bank, model, pivots)


if __name__ == "__main__":
    main()
