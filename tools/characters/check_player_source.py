"""Measure the shipped Mixamo CHR1 sources for a first-person body, without rendering.

Build Release x64 first. Requires NumPy and the same MSVC toolchain as the game.
python tools/characters/check_player_source.py --model crew_lead --out G:/review/player.json

Distances use glTF metres (+X left, +Y up, +Z forward), before player IK or
camera offsets. The eye reference is the cooker's plane at nose depth.
UV densities are geometric estimates at texture mip zero.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET

import numpy as np

ROOT = Path(__file__).resolve().parents[2]

CODE = r"""
#include <cstdio>
#include <string>
#include <stdexcept>
#include <fstream>
#include <ozz/animation/runtime/animation.h>
#include <ozz/animation/runtime/local_to_model_job.h>
#include <ozz/animation/runtime/sampling_job.h>
#include <ozz/animation/runtime/skeleton.h>
#include <ozz/base/containers/vector.h>
#include <ozz/base/maths/soa_transform.h>
#include <ozz/base/io/archive.h>
#include <ozz/base/io/stream.h>

template<class T> void load(const std::string& path, T& out){
    ozz::io::File file(path.c_str(),"rb");
    if(!file.opened())throw std::runtime_error(path);
    ozz::io::IArchive archive(&file);
    if(!archive.TestTag<T>())throw std::runtime_error(path);
    archive>>out;
}

int main(int argc, char** argv) try {
    if(argc != 6)return 1;
    const std::string id=argv[2],clip=argv[3],base=std::string(argv[1])+"/";
    const int frames=std::stoi(argv[4]);
    ozz::animation::Skeleton sk;
    ozz::animation::Animation anim;
    load(base+"skel_"+id+".ozz",sk);
    load(base+"anim_"+id+"_"+clip+".ozz",anim);
    ozz::animation::SamplingJob::Context ctx(sk.num_joints());
    ozz::vector<ozz::math::SoaTransform> local(sk.num_soa_joints());
    ozz::vector<ozz::math::Float4x4> models(sk.num_joints());
    std::ofstream out(argv[5],std::ios::binary);
    out<<anim.duration()<<"\n";
    for(auto name : sk.joint_names())out<<name<<"\n";
    out<<"\n";
    for(int k=0;k<frames;++k) {
        ozz::animation::SamplingJob sample;
        sample.animation=&anim;sample.context=&ctx;sample.ratio=float(k)/frames;
        sample.output=ozz::make_span(local);
        if(!sample.Run())return 2;
        ozz::animation::LocalToModelJob job;
        job.skeleton=&sk;job.input=ozz::make_span(local);job.output=ozz::make_span(models);
        if(!job.Run())return 3;
        out.write((char*)models.data(),int(models.size()*64));
    }
    return out.good()?0:4;
} catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());return 5;}
"""


def compile_probe(folder, code=CODE):
    """Use exactly the ozz implementation linked into the Release build."""
    src = ROOT / "MyPlanetEngine"
    project = ET.parse(src / "MyPlanetEngine.vcxproj")
    objects = [src / "x64/Release" / (Path(node.attrib["Include"]).stem + ".obj")
               for node in project.findall(".//{*}ClCompile[@Include]")
               if node.attrib["Include"].endswith(".cc") and "ozz-animation" in node.attrib["Include"]]
    if not objects or any(not obj.is_file() for obj in objects):
        raise RuntimeError("Build Release x64 first")
    compiler = max(Path(os.environ["ProgramFiles"]).glob(
        "Microsoft Visual Studio/2022/*/VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe"
    ))
    vc = compiler.parents[3]
    kit = max(Path(os.environ["ProgramFiles(x86)"]).glob("Windows Kits/10/Include/*/um/windows.h")).parents[1]
    lib = kit.parents[1] / "Lib" / kit.name
    env = dict(os.environ,
               INCLUDE=os.pathsep.join(map(str, [vc / "include", kit / "ucrt", kit / "shared", kit / "um", kit / "winrt"])),
               LIB=os.pathsep.join(map(str, [vc / "lib/x64", lib / "ucrt/x64", lib / "um/x64"])))
    (folder / "pose.cpp").write_text(code, encoding="utf-8")
    subprocess.run([compiler, "/nologo", "/std:c++17", "/O2", "/EHsc", "/utf-8", "/MD",
                    "/I", src, "/I", ROOT / "third_party/ozz-animation/include", "pose.cpp", *objects,
                    "/link", "/LTCG"],
                   env=env, cwd=folder, check=True)
    return folder / "pose.exe"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sources(bank):
    """Read the actual packed data and length of one walk cycle, bypassing authoring defaults."""
    data = np.memmap(bank / "characters.bin", mode="r", dtype="u1")
    magic, version, count, nm, nt, nv, ni, nj = struct.unpack_from("<8s7I", data)
    if magic != b"CHR1\0\0\0\0" or version != 1:
        raise ValueError("Expected CHR1 v1")
    placements = (bank / "placements.bin").read_bytes()
    sig, ver, _, _, _, _, n = struct.unpack_from("<8sI2dfII", placements)
    if sig != b"CHRPLC1\0" or ver != 2 or n != count:
        raise ValueError("Expected matching CHRPLC1 v2 stride table")
    strides = struct.unpack_from(f"<{count}f", placements, 40)
    names = np.frombuffer(data, "S64", nj, 36).astype(str).tolist()
    cursor = 36 + nj * 64
    widths = []
    for _ in range(nt):
        width, _, _, _, size = struct.unpack_from("<5I", data, cursor)
        widths.append(width)
        cursor += 20 + size
    materials = [struct.unpack_from("<8f4i4f", data, cursor + m * 64) for m in range(nm)]
    cursor += nm * 64
    vertices = cursor + count * (104 + nj * 64)
    indices = vertices + nv * 80
    if indices + ni * 4 != data.size:
        raise ValueError("Unexpected CHR1 buffer lengths")
    for idx, stride in enumerate(strides):
        name, *bounds, first, num, offset, length = struct.unpack_from("<64s6f4I", data, cursor)
        inv = np.frombuffer(data, "<f4", nj * 16, cursor + 104).reshape(nj, 4, 4).transpose(0, 2, 1)
        pos = np.frombuffer(data, "<20f", num, vertices + first * 80)
        faces = np.frombuffer(data, "<u4", length, indices + offset * 4).reshape(-1, 3) - first
        ids = pos[:, 12:14].copy().view("<u2")
        weights = pos[:, 14:18]
        if faces.max() >= num or ids.max() >= nj or not np.allclose(weights.sum(axis=1), 1):
            raise ValueError("Invalid skinning data")
        mat, = np.unique(pos[:, 18].copy().view("<u4"))
        material = materials[mat]
        if material[7] != 5 or material[8] < 0:
            raise ValueError("Expected one textured painterly material per model")
        yield (idx, name.rstrip(b"\0").decode(), bounds[4] - bounds[1], stride, names, inv,
               pos, faces, ids, weights, widths[material[8]], material[13], material[14])
        cursor += 104 + nj * 64


def dual_quaternions(bones):
    """Match CharBoneToDualQuat from Characters.hlsli (xyzw)."""
    rotation = bones[:, :3, :3]
    q = np.empty((len(bones), 4), dtype=bones.dtype)
    for k, a in enumerate(rotation):
        trace = a.trace()
        if trace > 0:
            s = np.sqrt(1 + trace) * 2
            q[k] = [(a[2, 1] - a[1, 2]) / s, (a[0, 2] - a[2, 0]) / s, (a[1, 0] - a[0, 1]) / s, s * .25]
        else:
            i = 2 - np.argmax(a.diagonal()[::-1])
            j, h = (i + 1) % 3, (i + 2) % 3
            s = np.sqrt(1 + a[i, i] - a[j, j] - a[h, h]) * 2
            q[k, [i, j, h, 3]] = [s * .25, (a[i, j] + a[j, i]) / s, (a[i, h] + a[h, i]) / s, (a[h, j] - a[j, h]) / s]
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    t = bones[:, :3, 3]
    return np.column_stack((q, .5 * (t * q[:, 3:] + np.cross(t, q[:, :3])), -.5 * (t * q[:, :3]).sum(axis=1)))


def skin(bones, points, indices, weights, ref):
    """Resolve the same quaternion hemispheres and dual parts as CharBlendDualQuats."""
    dq = dual_quaternions(bones)
    signs = (dq[indices, :4] * dq[ref, None, :4]).sum(axis=2)
    blend = np.einsum("nk,nkj->nj", np.where(signs < 0, -weights, weights), dq[indices])
    blend /= np.linalg.norm(blend[:, :4], axis=1, keepdims=True)
    qr, qd = blend[:, :4], blend[:, 4:]
    qd -= qr * (qr * qd).sum(axis=1, keepdims=True)
    r = qr[:, :3]
    rotation = np.cross(r, np.cross(r, points) + qr[:, 3:] * points)
    translation = qr[:, 3:] * qd[:, :3] - qd[:, 3:] * r + np.cross(r, qd[:, :3])
    return points + 2 * (rotation + translation)


def density(pos, faces, width):
    """Equivalent texels/m over an area. UV chart overlap is counted per triangle."""
    geom = pos[faces, :3]
    uv = pos[faces, 10:12]
    ab, ac = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    uv_area = np.abs(ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]).sum()
    area = np.linalg.norm(np.cross(geom[:, 1] - geom[:, 0], geom[:, 2] - geom[:, 0]), axis=1).sum()
    return dict(triangles=len(faces), texels_m=round(width * np.sqrt(uv_area / area)) if area > 0 else None)


def measure(archive, bank, probe, frames, clip, names, inv, pos, ids, weights, ref, eye, nose):
    """Sample raw poses with ozz and evaluate deformed soles including the toe geometry."""
    dest = probe.with_name("frames.bin")
    subprocess.run([probe, bank, str(archive), clip, str(frames), dest], check=True)
    with dest.open("rb") as src:
        duration = float(src.readline())
        joints = []
        while name := src.readline().strip():
            joints.append(name.decode())
        raw = np.frombuffer(src.read(), "<f4").reshape(frames, len(joints), 4, 4).transpose(0, 1, 3, 2)
    matrices = raw[:, [joints.index(s) for s in names]]
    palette = matrices @ inv
    if not np.allclose(np.linalg.det(palette[:, :, :3, :3]), 1., atol=.001):
        raise ValueError("Expected rigid bone transforms")
    pivots = ("Hips", "Head", "LeftLeg", "RightLeg", "LeftFoot", "RightFoot",
              "LeftArm", "LeftForeArm", "LeftHand", "LeftHandMiddle3",
              "RightArm", "RightForeArm", "RightHand", "RightHandMiddle3")
    joint_id = {name: names.index("mixamorig:" + name) for name in pivots}
    # Use rest height and side. One hero has no vertex predominantly weighted to RightFoot.
    boots = pos[:, 1] < .16
    sole_points = np.stack([skin(bones, pos[boots, :3], ids[boots], weights[boots], ref[boots])
                            for bones in palette])
    eye_ref = palette[:, joint_id["Head"]] @ [0., eye, nose, 1.]
    result = dict(sha256=sha(bank / f"anim_{archive}_{clip}.ozz"), duration_s=duration,
                  eye_plane_at_nose_depth_mean=eye_ref[:, :3].mean(axis=0).tolist(),
                  pivots_mean={key: matrices[:, j, :3, 3].mean(axis=0).tolist() for key, j in joint_id.items()},
                  pelvis_excursion=np.ptp(matrices[:, joint_id["Hips"], :3, 3], axis=0).tolist())
    for name, sign in (("left", 1), ("right", -1)):
        points = sole_points[:, pos[boots, 0] * sign > 0]
        sole = points[:, :, 1].min(axis=1)
        result[name] = dict(min_sole_y=sole.min(), mean_sole_y=sole.mean(), max_sole_y=sole.max(),
                            mean_tip_z=points[:, :, 2].max(axis=1).mean(),
                            sole_y_by_phase=sole.tolist())
        if clip == "walk":
            # Use backward ankle velocity in the lower half of its trajectory.
            # This estimates stride from the clip independently of the supplied value.
            ankle = matrices[:, joint_id[name.capitalize() + "Foot"], :3, 3]
            speed = (np.roll(ankle[:, 2], 1) - np.roll(ankle[:, 2], -1)) * frames / 2
            low = speed[(ankle[:, 1] <= np.median(ankle[:, 1])) & (speed > 0)]
            result[name]["low_ankle_travel_per_cycle_m"] = np.median(low) if len(low) else None
    return result


def report(source, bank, probe, frames):
    idx, name, height, stride, names, inv, pos, tri, ids, weights, width, eye, nose = source
    ref = ids[np.arange(len(ids)), weights.argmax(axis=1)]
    labels = [s.removeprefix("mixamorig:") for s in names]
    joint_names = np.array(labels)[ref[tri]]
    pivots = ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head",
              "LeftUpLeg", "LeftLeg", "LeftFoot", "RightUpLeg", "RightLeg", "RightFoot",
              "LeftArm", "LeftForeArm", "LeftHand", "RightArm", "RightForeArm", "RightHand")
    bind = np.linalg.inv(inv)[:, :3, 3]
    neck = np.isin(joint_names, ["Head", "Neck"]).any(axis=1)
    hands = (np.char.find(joint_names, "Hand") >= 0).all(axis=1)
    boots = pos[tri, 1].mean(axis=1) < .25
    legs = np.isin(joint_names, [side + part for side in ("Left", "Right")
                                 for part in ("UpLeg", "Leg", "Foot", "ToeBase")]).sum(axis=1) >= 2
    belt = ((pos[tri, 1].mean(axis=1) > .91) & (pos[tri, 1].mean(axis=1) < 1.17)
            & (np.abs(pos[tri, 0].mean(axis=1)) < .20))
    item = dict(name=name, index=idx, rest_height=height, walk_cycle_m=stride, triangles=len(tri),
                joints=len(names), color_width=width, eye_plane_y=eye, nose_z=nose,
                bind_pivots={k: bind[labels.index(k)].tolist() for k in pivots},
                dominant_vertices={k: int((ref == labels.index(k)).sum()) for k in pivots},
                animations=sorted(f.stem[len(f"anim_{idx}_"):] for f in bank.glob(f"anim_{idx}_*.ozz")),
                without_head_or_neck_triangles=int((~neck).sum()), skeleton_sha256=sha(bank / f"skel_{idx}.ozz"),
                boots=density(pos, tri[boots], width), legs=density(pos, tri[legs], width),
                waist_patch=density(pos, tri[belt], width), hands=density(pos, tri[hands], width))
    if probe:
        item["clips"] = {clip: measure(idx, bank, probe, frames, clip, names, inv, pos, ids, weights, ref, eye, nose)
                         for clip in ("idle", "walk", "sit_idle")}
    return item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, default=ROOT / "assets/banks/personnages")
    parser.add_argument("--model", action="append", help="Sample clips for this archetype. Repeat to compare models.")
    parser.add_argument("--frames", type=int, default=32)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not 4 <= args.frames <= 256:
        parser.error("Choose between 4 and 256 frames")
    models = set(args.model or ["crew_lead"])
    bank = args.bank.resolve()
    with tempfile.TemporaryDirectory() as work:
        probe = compile_probe(Path(work))
        items = [report(source, bank, probe if source[1] in models else None, args.frames) for source in sources(bank)]
    if not models <= {m["name"] for m in items}:
        parser.error("Requested archetype is missing")
    result = dict(axes="left, up, forward", units="metres", samples=args.frames, phase="frame index / samples",
                  characters_sha256=sha(bank / "characters.bin"), placements_sha256=sha(bank / "placements.bin"), models=items)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, default=float, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{len(items)} models, {len(models)} sampled, {args.frames} poses per clip in {args.out}")


if __name__ == "__main__":
    main()
