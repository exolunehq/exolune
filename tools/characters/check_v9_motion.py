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


def check_pivot(label, skin, local, faces, position, anchor, seated):
    """Read both paths from the aisle to the seat to compare support order."""
    order = slice(None, None, 1 if seated == -1 else -1)
    hips = position("Hips")[order]
    distance = length(hips-anchor)
    on_seat = np.flatnonzero(distance < .001)
    require(len(on_seat), label+" pelvis misses the cushion")
    contact = on_seat[0]
    # Require a half-second of planted boots before contact and of
    # supported rotation afterwards. The hip pivot must not slide.
    require(30 <= contact < len(hips)-30, label+" no distinct sitting and pivot phases")
    drift = distance[contact:].max()
    require(drift < .001, label+" pelvis slides on the cushion")
    def angle(direction):
        return np.rad2deg(np.arctan2(direction[:, 0], -direction[:, 1]))

    left = position("LeftLeg")[order]-hips
    right = position("RightLeg")[order]-hips
    yaw = angle(left+right)
    require(angle(left)[contact] > 30. and abs(angle(right)[contact]) < 12.,
            label+" one knee must still face the aisle and the other the pedals")
    require(abs(yaw[-1]) < 4., label+" knees do not face forward after sitting")
    require(np.diff(yaw[contact:]).max() < 1., label+" knees double back during the turn")

    # Test the rendered treads. The ankle can roll vertically as its
    # shin bends, so a fixed ankle height would miss heel penetration.
    vertices = local[np.unique(faces)]
    stance = slice(contact-30, contact+1)
    arrival, planted, treads = {}, {}, []
    for side in ("Right", "Left"):
        ankle = position(side+"Foot")[order]
        approach = ankle[:contact+1, :2]
        moving = np.flatnonzero(length(approach-ankle[contact, :2]) > .003)
        require(len(moving) and moving[-1] < contact-30, label+" "+side+" boot slides before sitting")
        planted[side] = moving[-1]+1
        x, y = ankle[contact, :2]-anchor[:2]
        inside = abs(x) < .13 and y < -.43
        outside = x > .48 and y > -.30
        require(inside if side == "Right" else outside, label+" "+side+" boot planted on wrong side")
        sole = vertices[(vertices[:, 1] < .05) & ((vertices[:, 0] > 0) == (side == "Left"))]
        require(len(sole), side+" boot missing from player skin")
        ids = sole[:, 12:14].copy().view("<u2")
        weights = sole[:, 14:18]
        dominant = ids[np.arange(len(ids)), weights.argmax(axis=1)]
        height = np.array([chr1.skin(palette, sole[:, :3], ids, weights, dominant)[:, 2].min()+1.240
                           for palette in skin[order][:contact+1]])
        treads.append(height)
        require(abs(height[stance]).max() < .005, label+" "+side+" boot loses deck support")
        # A moving boot must clear the deck even if the other boot is planted.
        swinging = length(np.diff(approach, axis=0)) > .024
        require(np.all(height[:-1][swinging] > .006), label+" "+side+" boot skates along the deck")
        # First sustained contact, including the final approach to the tread.
        moving = np.flatnonzero(length(ankle-ankle[-1]) > .001)
        require(len(moving) and moving[-1] > contact, label+" "+side+" boot reaches pedal early")
        arrival[side] = moving[-1]+1
    support = np.min(np.abs(treads), axis=0).max()
    require(support < .007 and np.min(treads) > -.007, label+" lost contact with the deck")
    require(planted["Left"]+18 < planted["Right"], label+" no separate step into the footwell")
    require(hips[:planted["Right"]+1, 2].min()-anchor[2] > .30, label+" crouched approach")
    # Measure the actual palm axis while the right arm clears the thigh.
    wrist = position("RightHand")[order]
    palm = .5*(position("RightHandIndex1")+position("RightHandPinky1"))[order]-wrist
    arm = wrist-position("RightForeArm")[order]
    bend = degrees(dot(normalise(arm), normalise(palm)))
    require(bend[:planted["Right"]+1].max() < 30., label+" right wrist folds during approach")
    descent = hips[planted["Left"]:contact+1, 2]
    require((descent-np.minimum.accumulate(descent)).max() < .020, label+" pelvis bounces during entry")
    stagger = arrival["Left"]-arrival["Right"]
    require(stagger >= 3, label+" feet land together or in the wrong order")
    print(f"{label} right plant {contact-planted['Right']} frames before sitting, "
          f"hip drift {1000*drift:.2f} mm, deck error {1000*support:.2f} mm, "
          f"pedal spacing {stagger} frames (aisle to seat order)")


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
    check_pivot(label, skin, local, faces, position, anchors[0], seated)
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
        # A wrist can follow a smooth arc while the elbow flips or lifts
        # above the head to evade the carrier. Check the bend itself.
        shoulder, elbow = position(side+"Arm"), position(side+"ForeArm")
        require((elbow-shoulder)[:, 2].max() < .10, label+" "+side+" elbow lifts too high")
        require(length(np.diff(elbow, axis=0)).max() < .04, label+" "+side+" elbow jumps")
        arm_bend = degrees(dot(normalise(elbow-shoulder), normalise(wrist-elbow)))
        require(arm_bend.max() < 150., label+" "+side+" elbow overflexes")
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


def check_clearance(model, bones, local, faces, hands, tri, slots, parked, seated):
    """Follow the moving throttle and the sleeves throughout both paths."""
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

    def patch(*parts):
        mask = np.logical_or.reduce([np.char.startswith(labels, part) for part in parts])
        selected = faces[mask[faces].all(axis=1)]
        require(len(selected), "Missing surface for "+parts[0])
        indices, remap = np.unique(selected, return_inverse=True)
        args = local[indices, :3], ids[indices], weights[indices], dominant[indices]
        return args, remap.reshape(-1, 3)

    # A tucked elbow can clear the equipment by cutting through the
    # jacket or the thigh. Check each sleeve against the same animated skin.
    clothing = patch("Spine", "Hips", "LeftUpLeg", "RightUpLeg")
    sleeves = {side: patch(side+"ForeArm") for side in ("Left", "Right")}
    for frame, palette in enumerate(palettes):
        def surface(mesh):
            args, remap = mesh
            return station.Surface(chr1.skin(palette, *args)[remap])
        jacket = surface(clothing)
        for side, sleeve in sleeves.items():
            require(not jacket.crosses(surface(sleeve)), f"{side} sleeve crosses clothing at frame {frame}")

    for side in ("Left", "Right"):
        for parts in (("Hand", "ForeArm", "Arm"), ("Leg", "UpLeg", "Foot", "ToeBase")):
            args, remap = patch(*(side+p for p in parts))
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
    check_clearance(model, bones, local, faces, hands, tri, slots, controls[1], frames-1)
    print(f"V9 limb and moving carrier checks passed ({len(steps)} poses).")


if __name__ == "__main__":
    main()
