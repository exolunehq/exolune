"""Verify the seated player's actual Ozz pose against the articulated rover.

After building Release x64, run python tools/tests/check_rover_driver.py.
Uses NumPy and the existing first-person player probe toolchain.
"""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/characters"))
import check_player_source as chr1
import check_v9_station as station


# Reuse the production CHR1 loader and palette recorder. Replace only the
# station-specific part of the probe, including the frame supplied to the IK.
DRIVER = r"""
    using namespace RoverMesh;
    const auto mesh=Build(0);
    std::ofstream wheel("steering.bin",std::ios::binary);
    for(auto i:mesh.indices){
        const auto& v=mesh.vertices[i];
        if(v.part==Steering)wheel.write((const char*)v.pos,12);
    }
    out.open("poses.bin",std::ios::binary);
    out.write((const char*)PilotEye,12);
    out.write((const char*)PedalCentre,12);
    out.write((const char*)PedalUp,12);
    out.write((const char*)RoverMesh::PedalNormal,12);
    out.write((const char*)&PedalSpacing,4);
    PlayerBodyFrame f;
    f.active=f.grounded=f.rover=true;
    f.foot=f.seatBase={-SeatBase[1],SeatBase[2],SeatBase[0]};
    f.seatForward={0,0,1};
    f.up={0,1,0};
    f.cushion=DriverSeat[2]-SeatBase[2];
    f.eye=PilotEye[2]-SeatBase[2];
    f.seat=1;
    unsigned count;
    read(count);
    for(unsigned n=0;n<count;++n){
        double demand;
        read(demand);
        f.roverSteer=demand;
        f.look=Rotate(f.seatForward,f.up,1.55*demand);
        // Recreate the render transform independently in the vehicle frame.
        const auto c=XMVectorSet(SteeringCentre[0],SteeringCentre[1],SteeringCentre[2],0);
        const auto axis=XMVectorSet(SteeringAxis[0],SteeringAxis[1],SteeringAxis[2],0);
        const auto live=XMMatrixTranslationFromVector(XMVectorNegate(c))*XMMatrixRotationAxis(axis,float(demand*SteeringTurn))
                       *XMMatrixTranslationFromVector(c);
        XMFLOAT4X4 rim;
        XMStoreFloat4x4(&rim,live);
        out.write((const char*)&rim,sizeof(rim));
        if(!crew.PosePlayer(f,1./60.,true,{},{0,0,1},{-1,0,0},{0,1,0},XMMatrixIdentity()))return 5;
    }
    std::ofstream access("access.bin",std::ios::binary);
    access.write((const char*)EntryGrip,3*sizeof(float));
    for(int n=0;n<=100;++n){
        const auto p=RoverBoarding::Sample(n*.01,{},0.,-.255);
        f.access=p;
        f.foot={-p.hip.y,p.hip.z,p.hip.x};
        f.transferForward={std::sin(p.heading),0.,std::cos(p.heading)};
        f.seat=p.seat;
        f.eye=p.eye.z-p.hip.z;
        f.roverSteer=0.;
        f.look=f.transferForward;
        access.write((const char*)&p.eye,3*sizeof(double));
        access.write((const char*)p.sole,6*sizeof(double));
        if(!crew.PosePlayer(f,.058,true,{},{0,0,1},{-1,0,0},{0,1,0},XMMatrixIdentity()))return 5;
    }
    return out.good() && wheel.good() && access.good()?0:6;
} catch(const std::exception& e){ std::fprintf(stderr,"%s\n",e.what());return 7; }
"""


def sample(folder):
    bank = ROOT/"assets/banks/personnages"
    model = next(m for m in chr1.sources(bank) if m[1]=="crew_lead")
    index, _, _, _, names, ibm, vertices, faces, *_ = model
    shared = station.PROBE
    source = (chr1.CODE[:chr1.CODE.index("int main(")] + shared[:shared.index("struct D3DApp")]
              + '\n#include "RoverMesh.h"\n' + shared[shared.index("int main("):shared.index("    Vec3d stick,lever;")]
              + DRIVER)
    executable = chr1.compile_probe(folder, source)
    demands = np.linspace(-1, 1, 25)
    with (folder/"model.bin").open("wb") as stream:
        stream.write(struct.pack("<3I", len(names), len(vertices), faces.size))
        for joint, matrix in zip(names, ibm):
            stream.write(struct.pack("<64s", joint.encode()))
            matrix.T.astype("<f4").tofile(stream)
        vertices.astype("<f4").tofile(stream)
        faces.astype("<u4").tofile(stream)
        stream.write(struct.pack("<I", len(demands)))
        demands.astype("<f8").tofile(stream)
    subprocess.run([executable, bank, str(index)], check=True, cwd=folder)
    with (folder/"local.bin").open("rb") as stream:
        stream.seek(2*5*4*3*4)  # two hands of five four-point shadow capsules
        count, = struct.unpack("<I", stream.read(4))
        local = np.fromfile(stream, "<f4", count*20).reshape(-1, 20)
        triangles = np.fromfile(stream, "<u4").reshape(-1, 3)
    with (folder/"poses.bin").open("rb") as stream:
        layout = np.fromfile(stream, "<f4", 13)
        poses = np.fromfile(stream, "<f4",len(demands)*(len(names)+2)*16).reshape(len(demands),len(names)+2,4,4).swapaxes(-1,-2)
        boarding = np.fromfile(stream, "<f4").reshape(101,len(names)+1,4,4).swapaxes(-1,-2)
    with (folder/"access.bin").open("rb") as stream:
        rail = np.fromfile(stream, "<f4",3)
        steps = np.fromfile(stream, "<f8").reshape(101,3,3)
    steering = np.fromfile(folder/"steering.bin", "<f4").reshape(-1, 3, 3)
    return names, ibm, local, triangles, layout, poses, station.Surface(steering), boarding, steps, rail


def joint_position(names, frames, side, bone):
    i = 1 + names.index("mixamorig:"+side+bone)
    return (frames[:,0] @ frames[:,i])[:,:3,3]


def elbow_posture(names, frames, side):
    """Measure the arm in chassis axes over both steering locks and free look."""
    shoulder, elbow, wrist = (joint_position(names, frames, side, bone)
                              for bone in ("Arm", "ForeArm", "Hand"))
    neutral = len(frames)//2
    drop = shoulder[:,2] - elbow[:,2]
    flare = (elbow[:,1] - shoulder[:,1]) * (1 if side == "Left" else -1)
    station.require(drop.min() > .07, f"{side} elbow rises towards the shoulder")
    station.require(.16 < drop[neutral] < .25, f"{side} elbow height in straight travel")
    station.require(np.all((flare > .01) & (flare < .12)), f"{side} arm flares or folds into torso")
    station.require(elbow[neutral,2] < wrist[neutral,2] - .04, f"{side} forearm slopes down")
    print(f"{side}: neutral elbow drop {drop[neutral]*100:.1f} cm, minimum {drop.min()*100:.1f} cm")


def wrist_angles(names, frames, side):
    """Angle at the wrist, independent of chassis orientation and finger curl."""
    def joint(bone):
        return joint_position(names, frames, side, bone)

    wrist = joint("Hand")
    forearm = wrist-joint("ForeArm")
    palm = .5*(joint("HandMiddle1")+joint("HandRing1"))-wrist
    cosine = np.sum(forearm*palm,axis=1)/(station.length(forearm)*station.length(palm))
    return np.degrees(np.arccos(np.clip(cosine,-1,1)))


def check():
    with tempfile.TemporaryDirectory() as work:
        names, ibm, local, faces, layout, poses, rim, boarding, steps, rail = sample(Path(work))
    eye, centre, up, normal = layout[:12].reshape(4,3)
    ids = local[:,12:14].copy().view("<u2")
    weights = local[:,14:18]
    dominant = ids[np.arange(len(ids)), weights.argmax(axis=1)]
    joints = np.asarray(names)[dominant]
    # The local vertex buffer can also contain the unused CHR1 hands.
    visible = np.zeros(len(local), bool)
    visible[faces] = True
    clear = 1.
    rail_gap = 1.
    right = visible & np.char.startswith(joints,"mixamorig:RightHand")
    gloves = []
    for side in ("Left", "Right"):
        hand = np.char.startswith(joints,"mixamorig:"+side+"Hand")
        gloves.append(faces[hand[faces].all(axis=1)])
        approach = wrist_angles(names, boarding, side)
        seated = wrist_angles(names, poses[:,1:], side)
        elbow_posture(names, poses[:,1:], side)
        # A free hand follows the solved forearm. Allow flexion for the
        # rail and for the yoke as the pilot takes control.
        station.require(approach[:36].max()<16, f"{side} free wrist bends on entry")
        station.require(approach.max()<46, f"{side} wrist folds at {np.argmax(approach)}%")
        station.require(np.abs(np.diff(approach)).max()<16, f"{side} wrist snaps on entry")
        station.require(seated.max()<43, f"{side} wrist folds at steering pose {np.argmax(seated)}")
        print(f"{side}: peak wrist bend {approach.max():.1f} deg boarding, {seated.max():.1f} deg steering")
    for n,row in enumerate(boarding):
        points = chr1.skin(row[0] @ row[1:] @ ibm, local[:,:3], ids, weights, dominant)
        clear = min(clear, station.length(points[visible]-steps[n,0]).min())
        # The steering is neutral during access. Check the actual glove
        # triangles before the fingers have finished closing, in both hands.
        for glove_faces in gloves:
            station.require(not rim.crosses(station.Surface(points[glove_faces])), f"glove enters yoke at {n}%")
        glove = points[right]-rail
        nearby = glove[np.abs(glove[:,2])<.19]
        clearance = np.linalg.norm(nearby[:,:2],axis=1).min(initial=1.)-.021
        rail_gap = min(rail_gap,clearance)
        if 49<=n<=52:
            station.require(clearance<.003, f"right glove loses loaded rail at {n}%")
        for side,begin,end in ((0,32,44),(1,44,55),(0,57,73)):
            if not begin <= n <= end:
                continue
            boot = visible & (local[:,1]<.05) & ((local[:,0]>0)==(side==0))
            gap = abs(points[boot,2].min()-steps[n,1+side,2])
            station.require(gap<.012, f"boot {side} misses tread by {gap*1000:.1f} mm at {n}%")
    station.require(clear>.075, "camera entered boarding body")
    station.require(-.001<rail_gap<.003, f"rail clearance {rail_gap*1000:.1f} mm")
    print(f"Access: {len(boarding)} poses, min body clearance {clear*1000:.1f} mm, rail gap {rail_gap*1000:.2f} mm")
    for i, side in enumerate(("Left", "Right")):
        prefix = "mixamorig:"+side
        palm = prefix+"Hand"
        # The palm blends into the moving wrist. Track the contact patches
        # on the ten finger pads, and test the whole hand for intersections.
        knees = np.isin(joints, [prefix+"UpLeg", prefix+"Leg"])
        sleeves = np.isin(joints, [prefix+"Arm", prefix+"ForeArm"])
        arms = faces[sleeves[faces].all(axis=1)]
        hands = gloves[i]
        legs = faces[knees[faces].all(axis=1)]
        boot = visible & (local[:,1]<.05) & ((local[:,0]>0)==(i==0))
        pedal = centre + [0, (1-2*i)*layout[-1], 0]
        worst = 0.
        for n, row in enumerate(poses):
            points = chr1.skin(row[1] @ row[2:] @ ibm, local[:,:3], ids, weights, dominant)
            station.require(station.length(points[visible]-eye).min()>.075, "Collar enters driver's eye")
            relative = (points-row[0,:3,3]) @ row[0,:3,:3]
            station.require(not rim.crosses(station.Surface(relative[hands])), f"{side} clips handle, pose {n}")
            station.require(not rim.crosses(station.Surface(relative[legs])), f"{side} knee hits yoke, pose {n}")
            thigh = station.Surface(points[legs])
            station.require(not station.Surface(points[arms]).crosses(thigh), f"{side} sleeve hits thigh, pose {n}")
            station.require(not station.Surface(points[hands]).crosses(thigh),
                            f"{side} hand hits knee, pose {n}")
            if n==0:
                contacts = []
                for digit in ("Index", "Middle", "Ring", "Pinky", "Thumb"):
                    start = len(contacts)
                    for j in np.flatnonzero(visible & np.char.startswith(joints, palm+digit)):
                        point = relative[j]
                        close = (rim.lo <= point+.002).all(axis=1) & (rim.hi >= point-.002).all(axis=1)
                        if close.any() and station.clearance(rim.triangles[close], point) < .002:
                            contacts.append(j)
                    station.require(len(contacts)>start, f"{side} {digit} leaves grip")
                reference = relative[contacts]
            worst = max(worst, station.length(relative[contacts]-reference).max())
            sole = points[boot]-pedal
            tread = (np.abs(sole[:,1])<.045) & (np.abs(sole @ up)<.06)
            gap = (sole[tread] @ normal).min()
            station.require(-.0001<gap<.002, f"{side} boot gap {gap*1000:.2f} mm, pose {n}")
        station.require(worst < .00015, f"{side} grip drifts by {worst*1000:.3f} mm")
        print(f"{side}: {len(poses)} steering poses, max grip drift {worst*1000:.3f} mm")


if __name__=="__main__":
    check()
