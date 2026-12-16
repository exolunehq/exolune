"""Check V9 boarding and release on the Ozz actor and the tailored player skin.

After a Release build, run python tools/characters/check_v9_motion.py from the root.
Uses the CPU station probe, including the guided turn back towards the aisle.
"""
import numpy as np

import check_v9_station as station
from check_v9_station import chr1, length, normalise, require


def dot(a, b):
    return (a*b).sum(axis=-1)


def degrees(cosine):
    return np.rad2deg(np.arccos(np.clip(cosine, -1., 1.)))


def peak_rotation(rotations):
    # trace(R0.T @ R1) gives the cosine of the shortest rotation.
    trace = (rotations[:-1]*rotations[1:]).sum(axis=(-1, -2))
    return degrees((trace-1.)*.5).max()


def check_knees(model, skin, local, faces, lateral):
    """Separate the skinned knee bands on the turning pelvis axis."""
    names, inverse_bind = model[4:6]
    vertices = local[np.unique(faces)]
    ids = vertices[:, 12:14].copy().view("<u2")
    weights = vertices[:, 14:18]
    dominant = ids[np.arange(len(ids)), weights.argmax(axis=1)]
    bands = []
    for side in ("Left", "Right"):
        thigh, shin = [names.index("mixamorig:"+side+part) for part in ("UpLeg", "Leg")]
        knee = np.linalg.inv(inverse_bind[shin])[1, 3]
        band = np.isin(dominant, [thigh, shin]) & (np.abs(vertices[:, 1]-knee) < .06)
        require(band.any(), side+" knee missing from the first-person mesh")
        bands.append(np.flatnonzero(band))
    indices = np.concatenate(bands)
    split = len(bands[0])
    args = vertices[indices, :3], ids[indices], weights[indices], dominant[indices]
    gaps = []
    for palette, axis in zip(skin, lateral):
        across = chr1.skin(palette, *args) @ axis
        gaps.append(across[:split].min()-across[split:].max())
    require(min(gaps) > .01, f"Knees meet in frame {np.argmin(gaps)}")
    return min(gaps)


def check_path(label, model, bones, local, faces, anchors, seated):
    names, inverse_bind = model[4:6]
    # The bind corrections put the authored joint frames on the same
    # lateral / up / forward axes. A yawing pelvis carries these axes along.
    skin = bones @ inverse_bind

    def position(name):
        return bones[:, names.index("mixamorig:"+name), :3, 3]

    def axes(name):
        return skin[:, names.index("mixamorig:"+name), :3, :3]

    lateral = axes("Hips")[:, :, 0]
    gap = check_knees(model, skin, local, faces, lateral)
    require(dot(position("LeftFoot")-position("RightFoot"), lateral).min() > .08,
            label+" boots crossed during the turn")
    for side in ("Right", "Left"):
        # During the last second of seating (first second of rising), the
        # wrist stays above the old lap rest even as the pelvis descends.
        wrist = position(side+"Hand")
        approach = slice(-60, None) if seated == -1 else slice(0, 60)
        height = (wrist-position("Hips"))[approach, 2]
        require(height.min() > .21, label+" "+side+" hand drops to the lap")
        require(length(np.diff(wrist, axis=0)).max() < .04, label+" "+side+" wrist jumps")
        for part in ("Arm", "ForeArm", "Hand"):
            require(peak_rotation(axes(side+part)) < 7., label+" "+side+part+" snaps")
        leg = label+" "+side
        thigh, shin, boot, toe = [side+part for part in ("UpLeg", "Leg", "Foot", "ToeBase")]
        knee, ankle = position(shin), position(boot)
        femur = normalise(knee-position(thigh))
        tibia = normalise(ankle-knee)
        bend = degrees(dot(femur, tibia))
        # Flexion magnitude alone also accepts a knee bending backwards.
        require(bend.min() > 5. and bend.max() < 115., leg+" reaches a knee limit")
        hinge = normalise(np.cross(femur, tibia))
        require(dot(hinge, lateral).min() > .8, leg+" knee folds out of plane")
        require(degrees(dot(lateral, axes(thigh)[:, :, 0])).max() < 40., leg+" thigh twists")
        twist = degrees(dot(axes(shin)[:, :, 0], axes(boot)[:, :, 0]))
        require(twist.max() < 35., leg+" ankle twists")
        require(degrees(dot(axes(shin)[:, :, 2], axes(boot)[:, :, 2])).max() < 50.,
                leg+" ankle overflexes")
        require(axes(toe)[:, 2, 1].min() > .6, leg+" toe turns over")
        require(length(np.diff(knee, axis=0)).max() < .04, leg+" knee snaps")
        require(length(np.diff(ankle, axis=0)).max() < .05, leg+" boot jumps")
        for joint in (thigh, shin, boot, toe):
            require(peak_rotation(axes(joint)) < 6., label+" "+joint+" changes abruptly")
        # A smooth path must still meet the inclined pedal at the handoff.
        require(dot(axes(toe)[seated, :, 2], anchors[5]) > .9999, leg+" misses the pedal angle")
        print(f"{leg} knee {bend.min():.1f}..{bend.max():.1f} deg, "
              f"ankle twist <= {twist.max():.1f} deg")
    print(f"{label} knee cloth gap >= {1000*gap:.1f} mm")


def check_carrier(model, bones, local, faces, hands, tri, slots, parked, seated):
    """Follow the actual lever transform during the step, including its hinge."""
    names, inverse_bind = model[4:6]
    centres, along, normal = hands[:, 0].transpose(1, 0, 2)
    axes = np.stack((along, normal, np.cross(along, normal)), axis=-1)
    undo = axes @ axes[seated].T
    require(length(centres-centres[seated]).max() > .5, "Throttle failed to lift during passage")
    lever = tri[(slots == 2).all(axis=1)] @ parked[:3, :3].T + parked[:3, 3]
    carrier = station.Surface(np.concatenate([lever, tri[(slots == 95).all(axis=1)]]))
    stick = station.Surface(tri[(slots == 1).all(axis=1)])
    ids = local[:, 12:14].copy().view("<u2")
    weights = local[:, 14:18]
    dominant = ids[np.arange(len(ids)), weights.argmax(axis=1)]
    labels = np.array([s.removeprefix("mixamorig:") for s in names])[dominant]
    palettes = bones @ inverse_bind
    for side in ("Left", "Right"):
        for parts in (("Hand", "ForeArm", "Arm"), ("Leg", "UpLeg")):
            mask = np.logical_or.reduce([np.char.startswith(labels, side+p) for p in parts])
            selected = faces[mask[faces].all(axis=1)]
            require(len(selected), side+" missing "+parts[0]+" chain")
            indices, remap = np.unique(selected, return_inverse=True)
            remap = remap.reshape(-1, 3)
            args = local[indices, :3], ids[indices], weights[indices], dominant[indices]
            for frame, palette in enumerate(palettes):
                points = chr1.skin(palette, *args)
                # Transform the skin into the parked carrier's coordinates.
                # Both the lever and its housing must stay clear of each limb.
                relative = (points-centres[frame]) @ undo[frame] + centres[seated]
                for fixture, xyz in ((carrier, relative), (stick, points)):
                    if (xyz.min(axis=0) > fixture.upper).any() or (xyz.max(axis=0) < fixture.lower).any():
                        continue
                    require(not fixture.crosses(station.Surface(xyz[remap])),
                            f"{side} {parts[0]} chain crosses a control at frame {frame}")


def main():
    tri, _, slots, pivots = station.read_station(chr1.ROOT / "assets/vaisseau/navette/vaisseau.vsx")
    bank = chr1.ROOT / "assets/banks/personnages"
    model = next(m for m in chr1.sources(bank) if m[1] == "crew_lead")
    # Two independent starts. Include t=0 and t=1 at the station's 60 Hz.
    frames = 201
    steps = np.zeros((2*frames, 3))
    steps[0, 0], steps[frames, 0] = 1, -1
    controls = station.control_state(pivots, 0, 0, 0, -1)
    poses = np.repeat(controls[None], len(steps), axis=0)
    anchors, _, hands, bones, _, local, faces = station.sample(bank, model, pivots, poses, steps=steps)
    check_path("Entry", model, bones[:frames], local, faces, anchors, -1)
    check_path("Exit", model, bones[frames:], local, faces, anchors, 0)
    check_carrier(model, bones, local, faces, hands, tri, slots, controls[1], frames-1)
    print(f"V9 limb and moving carrier checks passed ({len(steps)} poses).")


if __name__ == "__main__":
    main()
