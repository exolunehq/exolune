"""V9 station fit against the packed geometry and the actual player pose.

Check the full control envelope, then board and release both controls at
60 Hz with the stick centred and the throttle at its rear stop.

From the worktree root, build Release x64, then run
python tools/characters/check_v9_station.py
Requires NumPy and the same MSVC/Ozz toolchain as check_player_source.py.
All distances below are in metres in ship space (+X left, -Y forward, +Z up).
"""
import argparse
import itertools
from pathlib import Path
import struct
import subprocess
import tempfile

import numpy as np
import check_player_source as chr1

ENGINE = chr1.ROOT / "MyPlanetEngine"
PACK = "14bc9b85b49d98f1cf392ebd20d8fe740da4238a6e8ef8e530c9fcdb567f34fd"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_station(path):
    """Read the ship through its two pivots. Keep the cockpit's actual draw and pose labels."""
    data = path.read_bytes()
    tag, version, nv, ni, nd, nm, nt = struct.unpack_from("<4s6I", data)
    require((tag, version) == (b"VSX1", 4), "Expected a VSX4 transport")
    require(chr1.sha(path) == PACK, "The V9 cook changed. Review the station fit and material IDs.")
    verts = np.frombuffer(data, "<15f", nv, 28)
    idx = np.frombuffer(data, "<u4", ni, 28 + nv*60).reshape(-1, 3)
    draws = np.frombuffer(data, "<3I", nd, 28 + nv*60 + ni*4)
    offset = 28 + nv*60 + ni*4 + nd*12 + nm*96
    for _ in range(nt):
        offset += 8 + struct.unpack_from("<I", data, offset + 4)[0]
    require(struct.unpack_from("<I", data, offset)[0] == 2, "Incorrect number of pilot controls")
    pivots = np.frombuffer(data, "<6f", 2, offset + 4)
    materials = np.full(len(idx), -1)
    for first, count, material in draws.tolist():
        materials[first//3:(first+count)//3] = material
    # Keep triangles that intersect the station box, including large console panels.
    xyz = verts[idx, :3]
    keep = (xyz.max(axis=1) > [-.56, -5.15, -1.26]).all(axis=1)
    keep &= (xyz.min(axis=1) < [.56, -3.85, 0.]).all(axis=1)
    return xyz[keep].astype(float), materials[keep], verts[idx[keep], 14], pivots[:, :3]


# Feed a single CHR1 model to the normal player sampler and replace only the
# GPU upload with a stream of matrices. Include the same cockpit-frame reader
# used in the game. Neither a graphics device nor the application is started.
PROBE = r"""
#define NOMINMAX
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl.h>
#include <memory>
#include <array>
#include <functional>
#include <unordered_map>
#define private public
#include "Characters.h"
#undef private
#include "CharacterPlayer.cpp"
#include "CharacterPilot.cpp"
#include "CharacterWeapon.cpp"
#include "CharacterTailor.inl"
#include "V9Transfer.h"
#include "V9Armrest.h"

Characters::Characters() : mImpl(new Impl) {}
Characters::~Characters() = default;
static std::ofstream out;
void Characters::UploadPose(Actor&,size_t,bool,FXMMATRIX model,CXMMATRIX){
    XMFLOAT4X4 world;
    XMStoreFloat4x4(&world,model);
    out.write((char*)&world,sizeof(world));
    for(auto j:mModels[0].meshToOzz)out.write((char*)&mImpl->models[j],64);
}

struct D3DApp {
    Vec3d mShipPos{},mShipForward{0,0,1},mShipUp{0,1,0},mCamForward{0,0,1};
    V9Station::GripCycle mPilotGrip;
    V9Station::Posture mPilotPose{};
    struct Ship { XMFLOAT4X4 pose[2]; const Ship& Frame() const { return *this; } } mShip;
    bool V9PilotAvailable() const { return true; }
    PlayerBodyFrame PilotFrame() const;
};
PILOT_FRAME

int main(int argc,char** argv) try {
    using namespace V9Station;
    Characters crew;
    crew.mModels.resize(1);
    auto& m=crew.mModels[0];
    m.name="crew_lead";
    const std::string path=argv[1],id=argv[2];
    m.skeleton=std::make_unique<ozz::animation::Skeleton>();
    load(path+"/skel_"+id+".ozz",*m.skeleton);
    const char* clips[]={"idle","walk","talk","sit_idle"};
    for(int i:{0,1,3}){
        m.clips[i]=std::make_unique<ozz::animation::Animation>();
        load(path+"/anim_"+id+"_"+clips[i]+".ozz",*m.clips[i]);
    }
    std::ifstream in("model.bin",std::ios::binary);
    in.exceptions(std::ios::failbit|std::ios::badbit);
    auto read=[&](auto& x){ in.read((char*)&x,sizeof(x)); };
    read(crew.mJointCount); read(m.vertexCount); read(m.indexCount);
    m.invBind.resize(crew.mJointCount);
    auto names=m.skeleton->joint_names();
    for(auto& bone:m.invBind){
        char name[64]; read(name); read(bone);
        crew.mJointNames.emplace_back(name);
        int j=int(std::find(names.begin(),names.end(),std::string(name))-names.begin());
        if(j>=m.skeleton->num_joints())return 2;
        m.meshToOzz.push_back(j);
    }
    auto joint=[&](const std::string& n){
        return int(std::find(names.begin(),names.end(),"mixamorig:"+n)-names.begin());
    };
    auto& leg=m.seatedLegs;
    leg.pelvis=joint("Hips");
    leg.thighL=joint("LeftUpLeg");leg.calfL=joint("LeftLeg");leg.footL=joint("LeftFoot");
    leg.thighR=joint("RightUpLeg");leg.calfR=joint("RightLeg");leg.footR=joint("RightFoot");
    std::vector<Characters::RestVertex> vertices(m.vertexCount);
    std::vector<uint32_t> indices(m.indexCount);
    in.read((char*)vertices.data(),m.vertexCount*80);
    in.read((char*)indices.data(),m.indexCount*4);
    auto& impl=*crew.mImpl;
    impl.locals.resize(m.skeleton->num_soa_joints());
    impl.localsA=impl.locals; impl.localsB=impl.locals;
    impl.models.resize(m.skeleton->num_joints());
    crew.PreparePlayer(vertices,indices);
    if(!crew.mPilotFit)return 3;
    crew.TailorPlayer(vertices,indices);
    if(!impl.fittedFingers)throw std::runtime_error("Missing articulated player fingers");
    {
        std::ofstream close("local.bin",std::ios::binary);
        close.write((char*)impl.fingerCentres,sizeof(impl.fingerCentres));
        close.write((char*)&crew.mLocalVertices,sizeof(unsigned));
        close.write((char*)&vertices[crew.mLocalVertex],crew.mLocalVertices*sizeof(Characters::RestVertex));
        close.write((char*)&indices[crew.mLocalFirst],crew.mLocalCount*sizeof(uint32_t));
    }
    Vec3d stick,lever;
    read(stick);read(lever);
    if(!Matches(stick,lever,4.05,-.2)||Matches(stick,lever,3.47,-.84))return 4;
    out.open("poses.bin",std::ios::binary);
    out.exceptions(std::ios::failbit|std::ios::badbit);
    for(Vec3d v:{Pelvis,StickGrip,LeverGrip,PedalLeft,PedalRight,PedalTangent,PedalNormal})
        out.write((char*)&v,sizeof(v));
    for(double d:{GripDepth,PalmClearance})out.write((char*)&d,sizeof(d));
    D3DApp app;
    std::ifstream steps("steps.bin",std::ios::binary);
    V9Transfer::Cycle motion;
    auto sample=[&](double dt,bool history){
        if(steps.is_open()){
            XMFLOAT4X4 carrier{};
            SetArmrestPose(app.mShip.pose[V9Armrest::Lever-1],carrier,motion.Current().open);
        }
        auto f=app.PilotFrame();
        if(!f.pilot.active || f.pilot.grasp!=app.mPilotGrip.progress)return false;
        if(steps.is_open()){
            const auto pose=motion.Current();
            V9Transfer::Body(f,pose,{-pose.foot.x,pose.foot.z,-pose.foot.y},0.);
        }
        out.write((char*)&f.pilot.grasp,sizeof(double));
        for(auto& hand:f.pilot.hands)for(auto v:{hand.centre,hand.reach,hand.inward})
            out.write((char*)&v,sizeof(v));
        return crew.PosePlayer(f,dt,history,{},{-1,0,0},{0,0,-1},{0,1,0},XMMatrixIdentity());
    };
    // The posture sweep supplies one additional gaze and spring state per
    // control sample. Keep the normal contact and boarding run independent.
    std::ifstream views("views.bin",std::ios::binary);
    std::ofstream camera;
    if(views || steps)camera.open("camera.bin",std::ios::binary);
    unsigned count;read(count);
    for(unsigned i=0;i<count;++i){
        read(app.mShip.pose);
        if(steps.is_open()){
            // Replay independent entry and exit paths at 60 Hz. Start a
            // fresh actor history on the first frame of each path.
            double input[3];
            steps.read((char*)input,sizeof(input));
            if(!steps)return 9;
            const bool start=input[0]!=0.;
            constexpr double dt=1./60.;
            if(start){
                const bool leaving=input[0]<0;
                motion.Start(!leaving,V9Transfer::Sample(0,leaving),V9Transfer::Sample(1,leaving));
                app.mPilotGrip.Sit();
            }else motion.Advance(dt,input[1],input[2]);
            const auto p=motion.Current();
            const Vec3d eye{-p.eye.x,p.eye.z,-p.eye.y};
            const auto flat=Rotate(app.mShipForward,app.mShipUp,p.yaw);
            const auto right=Cross(app.mShipUp,flat);
            app.mCamForward=Rotate(flat,right,-p.pitch);
            const auto up=Rotate(Rotate(app.mShipUp,right,-p.pitch),app.mCamForward,p.roll);
            for(Vec3d v:{eye,app.mCamForward,up})camera.write((char*)&v,sizeof(v));
            if(!sample(dt,!start))return 10;
            continue;
        }
        if(camera.is_open()){
            double yaw,pitch,tilt;Vec3d sway;
            auto next=[&](auto& x){views.read((char*)&x,sizeof(x));};
            next(yaw);next(pitch);next(sway);next(tilt);
            if(!views)return 8;
            LimitLook(yaw,pitch);
            app.mPilotPose=ResolvePosture(yaw,pitch,sway,tilt,0.);
            auto eye=EyePosition(app.mPilotPose,app.mShipPos,app.mShipForward,app.mShipUp);
            const auto look=Rotate(app.mShipForward,app.mShipUp,yaw);
            const auto right=Normalize(Cross(app.mShipUp,look));
            app.mCamForward=Rotate(look,right,-pitch);
            const auto up=Rotate(Rotate(app.mShipUp,right,-pitch),app.mCamForward,tilt);
            for(Vec3d v:{eye,app.mCamForward,up})camera.write((char*)&v,sizeof(v));
        }
        if(!sample(.1,i>0))return 5;
    }
    if(camera.is_open())return 0;
    // Board and disembark on the parked ship, using the game's own clock.
    read(app.mShip.pose);
    auto& cycle=app.mPilotGrip;
    cycle.Sit();
    auto guided=[&](){
        app.mPilotPose=ResolvePosture(0.,cycle.Pitch(-.265),{},0.,cycle.Lift());
    };
    constexpr double dt=1./60.;
    for(unsigned frame=0;;++frame){
        guided();
        if(frame>600 || !sample(dt,frame>0))return 6;
        if(cycle.progress==1.)cycle.ToggleExit(false);
        if(cycle.Advance(dt,true)){
            guided();
            if(!sample(dt,true))return 6;
            break;
        }
    }
    return 0;
} catch(const std::exception& e){ std::fprintf(stderr,"%s\n",e.what());return 7; }
"""

def probe(directory):
    ship = (ENGINE / "D3DAppShip.cpp").read_text(encoding="utf-8-sig")
    method = ship[ship.index("static void SetArmrestPose("):ship.index("void D3DApp::UpdateShipCamera(")]
    preamble = chr1.CODE[:chr1.CODE.index("int main(")]
    return chr1.compile_probe(directory, preamble + PROBE.replace("PILOT_FRAME", method))


def transform(axis, angle):
    co, sn = np.cos(angle), np.sin(angle)
    return np.roll([[1, 0, 0], [0, co, -sn], [0, sn, co]], (axis, axis), axis=(0, 1))


def control_state(pivots, x, y, roll, throttle):
    matrices = np.tile(np.eye(4), (2, 1, 1))
    stick = transform(1, -.28*roll-.15*x) @ transform(0, .30*y) @ transform(2, -.19*x)
    lever = transform(0, .32 * throttle)
    for pose, rotation, origin in zip(matrices, [stick, lever], pivots):
        pose[:3, :3] = rotation
        pose[:3, 3] = origin - rotation @ origin
    return matrices


def control_states(pivots):
    # The V9 pose envelope from UpdateShipFrame. Vary the throttle
    # independently of stick pitch, horizontal travel and bank.
    for x, y, roll, throttle in itertools.product((0, -1, 1), repeat=4):
        yield control_state(pivots, x, y, roll, throttle)


def check_thumbnails(names, ibm, vertices, centres):
    """Keep the plate on the back of the thumb and above its shadow capsule."""
    bind = np.linalg.inv(ibm)
    masks = vertices[:, 19].copy().view("u1").reshape(-1, 4)
    ids = vertices[:, 12:14].copy().view("<u2")
    dominant = ids[np.arange(len(ids)), vertices[:, 14:18].argmax(axis=1)]
    for i, side in enumerate(("Left", "Right")):
        def bone(name):
            return names.index("mixamorig:"+side+"Hand"+name)

        tip = bone("Thumb3")
        base = bind[tip, :3, 3]
        axis = normalise(base-bind[bone("Thumb2"), :3, 3])
        radial = bind[bone("Index1"), :3, 3]-bind[bone("Pinky1"), :3, 3]
        across = normalise(np.cross(radial, axis))
        back = np.cross(axis, across)
        plate = (dominant == tip) & (masks[:, 1] >= 128)
        require(plate.any(), side+" missing thumbnail")
        points = vertices[plate, :3]
        require(np.ptp(points @ across) > .012, side+" pinched thumbnail")
        require((vertices[plate, 3:6] @ back).min() > .70, side+" thumbnail rolls onto the pad")
        edge = masks[plate, 3] >= 128
        x = points @ axis
        require(edge.any() and np.ptp(points[edge] @ across) > .007
                and x[edge].min() > x.min()+.80*np.ptp(x), side+" misplaced thumbnail edge")
        # Compare in bind space. The end of the occluder is in tip-bone space.
        end = base+bind[tip, :3, :3] @ centres[i, 4, 3]
        require(((points-end) @ back).min() > .006, side+" thumb casts a shadow on its own nail")


def sample(bank, model, pivots, poses, views=None, *, include_skin=False, steps=None):
    index, _, _, _, names, ibm, pos, faces, *_ = model
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        executable = probe(folder)
        if views is not None:
            np.asarray(views, dtype="<f8").reshape(len(poses), 6).tofile(folder / "views.bin")
        if steps is not None:
            np.asarray(steps, dtype="<f8").reshape(len(poses), 3).tofile(folder / "steps.bin")
        with (folder / "model.bin").open("wb") as stream:
            stream.write(struct.pack("<3I", len(names), len(pos), faces.size))
            for joint, matrix in zip(names, ibm):
                stream.write(struct.pack("<64s", joint.encode()))
                stream.write(matrix.T.astype("<f4").tobytes())
            stream.write(pos.astype("<f4").tobytes())
            stream.write(faces.astype("<u4").tobytes())
            stream.write(pivots.astype("<f8").tobytes())
            stream.write(struct.pack("<I", len(poses)))
            stream.write(poses.astype("<f4").tobytes())
            stream.write(control_state(pivots, 0, 0, 0, -1).astype("<f4").tobytes())
        subprocess.run([executable, bank.resolve(), str(index)], check=True, cwd=folder)
        if views is not None or steps is not None:
            camera = np.fromfile(folder / "camera.bin", "<f8").reshape(len(poses), 3, 3)
            camera = camera[:, :, [0, 2, 1]] * [-1, -1, 1]
        with (folder / "local.bin").open("rb") as stream:
            centres = np.fromfile(stream, "<f4", 2*5*4*3).reshape(2, 5, 4, 3)
            count, = struct.unpack("<I", stream.read(4))
            local = np.fromfile(stream, "<f4", count*20).reshape(-1, 20)
            local_faces = np.fromfile(stream, "<u4").reshape(-1, 3)
        check_thumbnails(names, ibm, local, centres)
        with (folder / "poses.bin").open("rb") as stream:
            station = np.fromfile(stream, "<f8", 21).reshape(-1, 3)
            offsets = np.fromfile(stream, "<f8", 2)
            rows = np.fromfile(stream, [("grasp", "<f8"), ("hands", "<f8", (2, 3, 3)),
                                        ("raw", "<f4", (len(names)+1, 4, 4))])
    # Convert actor-space to ship-space, keeping the pelvis as origin.
    hands = rows["hands"][..., [0, 2, 1]] * [1, -1, 1]
    hands[:, :, 0] += station[0]
    raw = rows["raw"].swapaxes(-1, -2)
    if steps is not None:
        require(rows["grasp"].min() == 0. and 0. < rows["grasp"].max() < .30,
                "The hands must begin to reach during the last part of the transfer")
    else:
        require((rows["grasp"][:len(poses)] == 1.).all(), "Flight samples must hold both controls")
    matrices = raw[:, :1] @ raw[:, 1:]
    if views is not None or steps is not None:
        return station, offsets, hands, matrices, camera, local, local_faces
    check_clearance(names, ibm, local, local_faces, matrices[[len(poses), -1]])
    result = station, offsets, hands, matrices, rows["grasp"][len(poses):]
    return result + (local, local_faces) if include_skin else result


def length(v):
    return np.linalg.norm(v, axis=-1)


def normalise(v):
    return v / length(v)[..., None]


def intersections(tri, origin, direction):
    """Signed distances through physical triangles, including the back face."""
    a, b, c = tri.transpose(1, 0, 2)
    edge, side = b - a, c - a
    p, rel = np.cross(direction, side), origin - a
    q = np.cross(rel, edge)
    det = (edge*p).sum(axis=1)
    keep = np.abs(det) > 1e-10
    den = np.where(keep, det, 1)
    u, v = (rel*p).sum(axis=1)/den, (q*direction).sum(axis=1)/den
    return ((side*q).sum(axis=1)/den)[keep & (u >= -1e-6) & (v >= -1e-6) & (u+v <= 1+1e-6)]


def clearance(triangles, point):
    """Distance from a joint to the nearest point of any panel or seat triangle."""
    close = (triangles.min(axis=1) < point+.16).all(axis=1) & (triangles.max(axis=1) > point-.16).all(axis=1)
    if not close.any():
        return .16
    tri = triangles[close]
    a, b, c = tri.transpose(1, 0, 2)
    e, f, r = b-a, c-a, point-a
    cross = np.cross(e, f)
    area = length(cross)
    n = cross / np.maximum(area[:, None], 1e-12)
    u = (np.cross(r, f)*n).sum(axis=1)
    v = (np.cross(e, r)*n).sum(axis=1)
    face = (area > 1e-12) & (u >= 0) & (v >= 0) & (u+v <= area)
    dist = np.where(face, np.abs((n*r).sum(axis=1)), np.inf)
    for k in range(3):
        edge = tri[:, (k+1)%3] - tri[:, k]
        rel = point - tri[:, k]
        t = np.clip((rel*edge).sum(axis=1) / np.maximum(length(edge)**2, 1e-14), 0, 1)
        dist = np.minimum(dist, length(rel - t[:, None]*edge))
    return dist.min()


def check_hand_seams(side, vertices, faces, wrist):
    """A texture split must stay welded after skinning. Only the cuff is open."""
    points, first, weld = np.unique(vertices[:, :3], axis=0, return_index=True, return_inverse=True)
    weld = weld.reshape(-1)
    influences = vertices[:, 12:18].copy().view("<u4")
    require(np.array_equal(influences, influences[first[weld]]), side+" split across a skin seam")
    triangles = weld[faces]
    directed = np.concatenate([triangles[:, [i, (i+1) % 3]] for i in range(3)])
    require(len(np.unique(directed, axis=0)) == len(directed), side+" reversed or doubled face")
    edges, count = np.unique(np.sort(directed, axis=1), axis=0, return_counts=True)
    border = points[edges[count == 1]]
    require(len(border) and length(border - wrist).max() < .065, side+" open palm or finger")


def check_clearance(names, ibm, local, faces, frames):
    """Keep the incoming and departing palms off the legs at the handoff."""
    ids = local[:, 12:14].copy().view("<u2")
    weights = local[:, 14:18]
    dominant = ids[np.arange(len(ids)), weights.argmax(axis=1)]
    require(faces.max() < len(local) and ids.max() < len(names), "Invalid close skin")
    require(np.isfinite(local[:, :12]).all() and np.allclose(weights.sum(axis=1), 1.), "Invalid joint patch")
    masks = local[:, 19].copy().view("u1").reshape(-1, 4)
    labels = np.array([s.removeprefix("mixamorig:") for s in names])[dominant]
    active = np.zeros(len(local), bool)
    active[faces] = True
    require((masks[active].max(axis=0) > 0).all(), "Missing close hand detail")
    for pose in frames:
        xyz = chr1.skin(pose @ ibm, local[:, :3], ids, weights, dominant)
        for side in ("Left", "Right"):
            hand = xyz[active & np.char.startswith(labels, side+"Hand")]
            leg = np.isin(labels, [side+"UpLeg", side+"Leg"])
            triangles = xyz[faces[leg[faces].all(axis=1)]]
            # Project palm and fingertip samples down the ship vertical.
            triangles = triangles[((triangles[:, :, :2].max(axis=1) >= hand[:, :2].min(axis=0)) &
                                   (triangles[:, :, :2].min(axis=1) <= hand[:, :2].max(axis=0))).all(axis=1)]
            # Broad phase in the plane keeps only the cloth under each ray.
            lo = triangles[:, :, :2].min(axis=1)
            hi = triangles[:, :, :2].max(axis=1)
            gap = np.inf
            for point in hand:
                nearby = ((lo <= point[:2]) & (hi >= point[:2])).all(axis=1)
                if nearby.any():
                    hit = intersections(triangles[nearby], point, np.array([0., 0., -1.]))
                    if len(hit):
                        gap = min(gap, hit.min())
            require(gap > .03, f"{side} hand drops to thigh at handoff ({gap*1000:.2f} mm)")


def check_geometry(tri, materials, slots, station, poses, hands):
    pelvis, stick, lever, left, right, tangent, normal = station
    seat_z = intersections(tri[materials == 33], [.09, -4.25, 0], np.array([0, 0, 1.]))
    require(abs(pelvis[2] - seat_z.max() - .105) < .001, "Pelvis lifted off cushion")
    for pedal in [left, right]:
        # At least three separated ribs must be on the sole plane.
        for along in [-.048, 0., .048]:
            z = intersections(tri[materials == 13], pedal + along*tangent, normal)
            require(len(z) and abs(z.max()) < .002, "Pedal anchor misses tread")
    for i, centre in enumerate([lever, stick]):
        slot = 1-i
        skin = tri[(slots == slot+1).all(axis=1)]
        radius = intersections(skin, centre, hands[0, i, 2])
        require((np.abs(radius-.015) < .004).any() and (np.abs(radius+.015) < .004).any(),
                "Grip misses rigid control")
        attachment = poses[:, slot, :3] @ np.append(centre, 1.)
        require(np.max(length(attachment - hands[:, i, 0])) < 2e-6, "Wrong moving part or pivot")


def grip_depth(tri, verts):
    """Test the skinned hand against the complete grip, including protruding buttons."""
    verts = verts[((verts >= tri.min(axis=(0, 1))) & (verts <= tri.max(axis=(0, 1)))).all(axis=1)]
    if not len(verts):
        return 0.
    # Odd ray parity selects interior samples. Use an oblique ray to avoid
    # axis-aligned edges. Only those few vertices need exact triangle distances.
    a, b, c = tri.transpose(1, 0, 2)
    e, f = b-a, c-a
    ray = np.array([.411, .29, .86422])
    p = np.cross(ray, f)
    det = (e*p).sum(axis=1)
    # Precompute the ray test's two barycentric coordinates and depth as
    # linear functions of each sample. Skip faces parallel to the ray.
    keep = np.abs(det) > 1e-12
    axes = np.stack((p, np.cross(e, ray), np.cross(e, f)))[:, keep] / det[None, keep, None]
    origin = (a[keep]*axes).sum(axis=2)[:, None, :]
    depth = 0.
    for j in range(0, len(verts), 256):
        points = verts[j:j+256]
        u, v, h = np.einsum("ni,kmi->knm", points, axes) - origin
        hit = (u >= 0) & (v >= 0) & (u+v <= 1) & (h > 0)
        for point in points[hit.sum(axis=1) % 2 == 1]:
            depth = max(depth, clearance(tri, point))
    return depth


class Surface:
    """Triangle bounds in the palm frame or ship space."""

    def __init__(self, triangles):
        self.triangles = triangles
        a, b, c = triangles.transpose(1, 0, 2)
        self.lo = np.minimum(a, np.minimum(b, c))
        self.hi = np.maximum(a, np.maximum(b, c))
        self.lower = self.lo.min(axis=0)
        self.upper = self.hi.max(axis=0)

    def near(self, other):
        return np.flatnonzero(((self.lo <= other.upper) & (self.hi >= other.lower)).all(axis=1))

    def crosses(self, other):
        # Reject disjoint fingers before pairing individual triangles.
        if (self.lower > other.upper).any() or (other.lower > self.upper).any():
            return False
        a, b = self.near(other), other.near(self)
        overlap = np.ones((len(a), len(b)), bool)
        for k in range(3):
            overlap &= (self.lo[a, k, None] <= other.hi[b, k]) & (self.hi[a, k, None] >= other.lo[b, k])
        i, j = np.nonzero(overlap)
        if not len(i):
            return False
        first, second = self.triangles[a[i]], other.triangles[b[j]]
        return self.through(first, second) or self.through(second, first)

    @staticmethod
    def through(edges, faces):
        def dot(x, y):
            return (x*y).sum(axis=-1)

        # Intersect each edge with the face plane, then test barycentrics.
        o = faces[:, :1]
        e, f = faces[:, 1:2]-o, faces[:, 2:3]-o
        n = np.cross(e, f)
        start = dot(edges-o, n)
        end = np.roll(start, -1, axis=1)
        t = start / np.where(start != end, start-end, 1.)
        p = edges-o + (np.roll(edges, -1, axis=1)-edges)*t[..., None]
        u, v = dot(np.cross(p, f), n), dot(np.cross(e, p), n)
        return ((start*end < 0) & (u >= 0) & (v >= 0) & (u+v <= dot(n, n))).any()


def check_closed_thumb(side, along, points):
    """Measure the posed profile and the inside of the interphalangeal bend."""
    def section(x):
        distance = np.abs(along-x)
        return distance < distance.min()+.00005

    # Measure across the whole pad, independent of nail coverage and roll.
    pad = points[section(.5*along.max())]
    width = length(pad[:, None]-pad).max()
    require(.019 < width < .024, f"{side} thumb pad width {width*1000:.2f} mm")
    # A fingertip can still touch its target while the inner fold collapses.
    before, after = section(-.010), section(.010)
    span = along[after].mean()-along[before].mean()
    inside = length(points[before, None]-points[after]).min()
    require(inside > .45*span, f"{side} thumb crease compressed to {inside/span:.0%}")
    print(f"{side}: closed thumb width {width*1000:.2f} mm, inner span {inside*1000:.2f} mm")


def check_grasp(side, jid, vertices, dominant, faces, bind, grip, held_skin, skin, basis):
    """Require contact beyond the distal joints on the final owner mesh."""
    rest = held_skin[0]
    nail = vertices[:, 19].copy().view("u1").reshape(-1, 4)[:, 1]
    pads = np.zeros(len(vertices), bool)
    digits = {}
    gaps = []
    fixture = Surface(grip)
    for index, points in enumerate(held_skin):
        require(not fixture.crosses(Surface(points[faces])), f"{side} hand crosses grip in pose {index}")
    for finger in ("Index", "Middle", "Ring", "Pinky", "Thumb"):
        bones = [jid("Hand"+finger+str(n)) for n in (1, 2, 3)]
        # Exclude the shared web from inter-finger tests.
        digits[finger] = faces[np.isin(dominant, bones)[faces].all(axis=1)]
        _, mid, end = bind[bones, :3, 3]
        along = (vertices[:, :3]-end) @ normalise(end-mid)
        distal = dominant == bones[-1]
        require(distal.any() and len(digits[finger]), side+" missing "+finger)
        require(nail[distal].max() > 0, side+" missing nail on "+finger)
        if finger == "Thumb":
            thumb = np.isin(dominant, bones[1:])
            check_closed_thumb(side, along[thumb], rest[thumb])
        pad = distal & (along > .25*along[distal].max()) & (nail == 0)
        pads |= pad
        # The nearest joint can sit on the control while the pad floats.
        # Check several points of the pad against the exact grip triangles.
        distances = []
        for v in rest[pad]:
            nearby = ((fixture.lo <= v+.0015) & (fixture.hi >= v-.0015)).all(axis=1)
            if nearby.any():
                distances.append(clearance(grip[nearby], v))
        distances = np.array(distances or [np.inf])
        require((distances < .0015).sum() >= 4 and distances.min() < .001,
                f"{side} {finger} pad misses grip by {distances.min()*1000:.2f} mm")
        gaps.append(distances.min()*1000)

    drift = length(held_skin[:, pads]-rest[pads]).max()
    require(drift < .0001, f"{side} pad drift {drift*1000:.3f} mm")
    for frame, (points, axes) in enumerate(zip(skin, basis)):
        local = points @ axes
        surfaces = {finger: Surface(local[indices]) for finger, indices in digits.items()}
        for a, b in itertools.combinations(surfaces, 2):
            require(not surfaces[a].crosses(surfaces[b]),
                    f"{side} {a} crosses {b} at sample {frame}")
    print(f"{side}: pad gaps {min(gaps):.2f}..{max(gaps):.2f} mm, max pad drift {drift*1000:.3f} mm")


def check_gesture(side, gesture, jid, rotations, gap, offsets, control, skin, faces):
    """Check both directions at 60 Hz. The hands may take different arcs."""
    peak = np.argmax(gesture)
    require(min(gap[0], gap[-1]) > offsets[0], side+" hand stayed on the control")
    rest = skin[[0, -1]]
    outside = np.maximum(control.min(axis=(0, 1))-rest, rest-control.max(axis=(0, 1)))
    require(length(np.maximum(outside, 0.)).min() > offsets[1], side+" fingertips did not clear the control")
    for path in (gap[:peak], gap[peak+1:]):
        require(((path > offsets[1]) & (path < offsets[0])).any(), side+" hand skipped the reach")
    # Relative rotations of adjacent skin matrices isolate the two outer
    # knuckles, including the final phalanx beyond the last joint position.
    # Check the excursion above angular noise in both directions.
    for finger in ("Index", "Middle", "Ring", "Pinky", "Thumb"):
        bones = [jid("Hand"+finger+str(n)) for n in (1, 2, 3)]
        for parent, child in zip(bones, bones[1:]):
            trace = (rotations[:, parent]*rotations[:, child]).sum(axis=(1, 2))
            bend = np.degrees(np.arccos(np.clip((trace-1)*.5, -1, 1)))
            for path in (slice(0, peak+1), slice(None, peak-1, -1)):
                near = bend[path][gap[path] < offsets[1]]
                require(near.min()+1 < bend[path][0] < bend[peak]-1,
                        side+" "+finger+" did not open, curl and release")
    # Include the actual tips and thumb, beyond the last joint. No skin
    # vertex should jump by the whole palm clearance in a single frame.
    jump = length(np.diff(skin, axis=0)).max()
    require(jump < offsets[1], side+" hand discontinuity")
    require(length(skin[0]-skin[-1]).max() < .003, side+" hand did not return to rest")
    fixture = Surface(control)
    for frame, points in enumerate(skin):
        require(not fixture.crosses(Surface(points[faces])),
                f"{side} hand crosses grip at gesture frame {frame}, grasp {gesture[frame]:.3f}")
    print(f"{side}: initial reach {gap[0]*1000:.1f} mm, max skin step {jump*1000:.1f} mm")


def check_pose(tri, slots, model, station, offsets, hands, matrices, gesture, poses):
    peak = np.argmax(gesture)
    require(0. < gesture[0] == gesture[-1] < .30 and gesture[peak] == 1.
            and (np.diff(gesture[:peak+1]) > 0).all() and (np.diff(gesture[peak:]) < 0).all(),
            "The pilot did not complete a reversible grip cycle")
    held = np.ones(len(hands), dtype=bool)
    held[-len(gesture):] = gesture == 1.
    fixed = tri[np.isin(slots, [0, 95]).all(axis=1)]
    names, ibm, pos, faces = model
    ids = pos[:, 12:14].copy().view("<u2")
    weights = pos[:, 14:18]
    # The local vertex buffer can still contain the original CHR1 fingers.
    # Only faces submitted for the player take part in the fit.
    active = np.zeros(len(pos), bool)
    active[faces] = True
    labels = [n.removeprefix("mixamorig:") for n in names]
    bind = np.linalg.inv(ibm)
    palette = matrices @ ibm
    pelvis = matrices[:, labels.index("Hips"), :3, 3]
    require(np.max(length(pelvis - station[0])) < .001, "Pilot left the station")
    dominant = ids[np.arange(len(ids)), weights.argmax(axis=1)]
    for i, side in enumerate(("Left", "Right")):
        def jid(part):
            return labels.index(side + part)

        def joint(part):
            return matrices[:, jid(part), :3, 3]

        for chain in [("Arm", "ForeArm", "Hand"), ("UpLeg", "Leg", "Foot")]:
            for a, b in zip(chain, chain[1:]):
                rest = length(bind[jid(a), :3, 3]-bind[jid(b), :3, 3])
                error = length(joint(a)-joint(b)) - rest
                require(np.max(np.abs(error)) < .001, side+" limb stretched")
        elbow = min(clearance(fixed, point) for point in joint("ForeArm"))
        knee = min(clearance(fixed, point) for point in joint("Leg"))
        require(elbow > .045 and knee > .080, side+" elbow or knee inside station")
        # Use the bent hand itself to recover the grasp frame.
        wrist = joint("Hand")
        index, pinky = joint("HandIndex1"), joint("HandPinky1")
        reach = normalise(.5*(index+pinky)-wrist)
        inward = (1-2*i)*normalise(np.cross(reach, index-pinky))
        palm = wrist + offsets[0]*reach + offsets[1]*inward
        gap = length(palm - hands[:, i, 0])
        drift = gap[held].max()
        require(drift < .001, side+" hand drifted from grip")
        require(np.max(length(reach[held]-hands[held, i, 1])) < .01
                and np.max(length(inward[held]-hands[held, i, 2])) < .01,
                side+" hand lost control orientation")
        fingers = active & np.array([n.startswith(side+"Hand") for n in labels])[dominant]
        hand_faces = np.cumsum(fingers)[faces[fingers[faces].all(axis=1)]] - 1
        check_hand_seams(side, pos[fingers], hand_faces, bind[jid("Hand"), :3, 3])
        hand = (pos[fingers, :3], ids[fingers], weights[fingers], dominant[fingers])
        grip = tri[(slots == 2-i).all(axis=1)]
        skin = np.stack([chr1.skin(b, *hand) for b in palette])
        # Return held hands to the grip frame with each actual control
        # transform. The palm, pads and thumb must follow together.
        controls = poses[held, 1-i]
        held_skin = (skin[held]-controls[:, None, :3, 3]) @ controls[:, :3, :3]
        depth = grip_depth(grip, held_skin[0])
        require(depth < .0001, side+" fingers pass through the grip")
        pose = poses[-1, 1-i]
        control = grip @ pose[:3, :3].T + pose[:3, 3]
        basis = np.stack((reach, inward, np.cross(reach, inward)), axis=-1)
        check_grasp(side, jid, pos[fingers], dominant[fingers], hand_faces, bind, grip, held_skin, skin, basis)
        motion = slice(-len(gesture), None)
        check_gesture(side, gesture, jid, palette[motion, :, :3, :3], gap[motion], offsets,
                      control, skin[motion], hand_faces)
        # Heel vertices may be skinned to the shin. Test actual dual-quaternion
        # skin at the tread across the complete sequence, including both stops.
        boots = active & ((pos[:, 0] > 0) == (i == 0)) & (pos[:, 1] < .05)
        verts = np.stack([chr1.skin(b, pos[boots, :3], ids[boots], weights[boots], dominant[boots])
                          for b in palette])
        sole = verts-station[3+i]
        band = (np.abs(sole @ station[5]) < .090) & (np.abs(sole[:, :, 0]) < .035)
        gap = np.where(band, sole @ station[6], np.inf).min(axis=1)
        require(np.max(np.abs(gap)) < .003 and verts[:, :, 2].min() > -1.240, side+" boot misses support")
        for along in (-.048, .048):
            rib = band & (np.abs(sole @ station[5] - along) < .020)
            support = np.where(rib, sole @ station[6], np.inf).min(axis=1)
            require(np.abs(support).max() < .003, side+" heel or forefoot lifted off tread")
        print(f"{side}: grip error {drift*1000:.3f} mm, sole gap {gap.min()*1000:.2f}..{gap.max()*1000:.2f} mm, "
              f"finger inset {depth*1000:.2f} mm, knee {knee*1000:.1f} mm, elbow {elbow*1000:.1f} mm")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ship", type=Path, default=chr1.ROOT / "assets/vaisseau/navette/vaisseau.vsx")
    parser.add_argument("--bank", type=Path, default=chr1.ROOT / "assets/banks/personnages")
    args = parser.parse_args()
    tri, materials, slots, pivots = read_station(args.ship)
    model = next(m for m in chr1.sources(args.bank) if m[1] == "crew_lead")
    poses = np.array(list(control_states(pivots)))
    station, offsets, hands, matrices, gesture, vertices, faces = sample(
        args.bank, model, pivots, poses, include_skin=True)
    parked = control_state(pivots, 0, 0, 0, -1)
    all_poses = np.concatenate((poses, np.repeat(parked[None], len(gesture), axis=0)))
    check_geometry(tri, materials, slots, station, all_poses, hands)
    local = model[4], model[5], vertices, faces
    check_pose(tri, slots, local, station, offsets, hands, matrices, gesture, all_poses)
    print(f"V9 contact checks passed ({len(poses)} held poses, {len(gesture)} gesture frames).")


if __name__ == "__main__":
    main()
