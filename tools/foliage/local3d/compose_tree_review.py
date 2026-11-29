"""Assemble the planetary tree candidates into a complete external review bank."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from check_local3d_native import assets
from check_root_materials import check as check_roots

ROLES = {
    "boreal_spruce": (31,63),
    "boreal_spruce_compact": (32,61),
    "boreal_spruce_windshaped": (33,62),
    "boreal_scots_pine": (34,64),
    "dead_conifer_snag": (35,65),
    "savanna_acacia": (51,52),
    "temperate_birch": (71,),
    "tropical_palm": (84,),
    "tropical_tree_fern": (89,),
}
PAYLOAD = ("mesh.bin","material.bin","lighting.bin","impostor.bin","impostor_light.bin","form.bin","lods.bin")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def assemble(base, native, out):
    base, native, out = base.resolve(), native.resolve(), out.resolve()
    if out.exists():
        raise ValueError(f"Use a fresh bank directory: {out}")
    inherited = read(base/"bank-report.json")
    header,*records = (base/"biomes.txt").read_text(encoding="ascii").splitlines()
    if header != "FOLBIO03 91" or len(records) != 91:
        raise ValueError("Expected the 91-role generated ground-flora catalogue")
    rows = [r.split() for r in records]
    original = {name: base/name for name,_,_ in rows}
    origins = dict(original)
    reports = {}
    for name,slots in ROLES.items():
        folder = native/name
        report = read(folder/"native-report.json")
        source = Path(report["source"])
        topology = read(source.parent/"topology.json")
        source_hash = sha(source)
        if report["name"] != name or source_hash != report["source_sha256"]:
            raise ValueError(f"Cook differs from its source: {name}")
        if topology["source_sha256"] != source_hash or topology["suspect"]:
            raise ValueError(f"Unverified branch topology: {name}")
        stream = assets(folder)
        if len(stream["levels"]) != 7:
            raise ValueError(f"Missing geometry levels: {name}")
        roots = check_roots(folder) if report["shrub_family"] is None else None
        for slot in slots:
            kind = rows[slot][1]
            if (kind == "2") != (report["shrub_family"] is not None):
                raise ValueError(f"Plant class differs from role {slot}")
            rows[slot] = [name,kind,str(report["leaf_mask"])]
        origins[name] = folder/name
        reports[name] = {"roles":slots,"source":str(source),"source_sha256":source_hash,
                         "topology":str(source.parent/"topology.json"),
                         "cooker_report":str(folder/"native-report.json"),
                         "levels":[l["triangles"] for l in stream["levels"]],
                         "root_materials":roots, "runtime_sha256":{
                             key:value for key,value in stream["hashes"].items() if key in PAYLOAD}}

    # Existing oak compaction/spread/wind variants occupy 72..74 in this bank.
    # Fill the second former legacy broadleaf role with its spreading oak.
    if rows[73][0] != "oak_spreading" or rows[75][1] != "1":
        raise ValueError("Expected the temperate oak family of the base review")
    rows[75] = rows[73].copy()
    names = {row[0] for row in rows}
    if not original.keys() <= names:
        raise ValueError(f"A base model lost its last role: {original.keys()-names}")
    legacy = [entry for entry in inherited["legacy_roles"] if rows[entry["slot"]][0] == entry["model"]]
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        candidate = Path(temp)/"bank"
        candidate.mkdir()
        digests = {}
        for name in sorted(names):
            folder = candidate/name
            folder.mkdir()
            source = origins[name]
            digests[name] = {}
            for filename in PAYLOAD:
                src, dst = source/filename, folder/filename
                if not src.is_file():
                    if filename in ("mesh.bin","impostor.bin","lighting.bin"):
                        raise FileNotFoundError(src)
                    continue
                try:
                    os.link(src,dst)
                except OSError:
                    shutil.copyfile(src,dst)
                digest = sha(dst)
                if src.stat().st_dev != dst.stat().st_dev and sha(src) != digest:
                    raise ValueError(f"Payload changed during composition: {src}")
                digests[name][filename] = digest
            if name in reports and digests[name] != reports[name]["runtime_sha256"]:
                raise ValueError(f"Published catalogue differs from the audited cook: {name}")
        manifest = candidate/"biomes.txt"
        manifest.write_bytes((header+"\n"+"\n".join(" ".join(row) for row in rows)+"\n").encode("ascii"))
        checksums = {"biomes.txt":sha(manifest)}
        checksums.update({f"{name}/{file}":value for name,files in digests.items() for file,value in files.items()})
        fingerprint = "".join(f"{value}  {path}\n" for path,value in sorted(checksums.items()))
        report = {"base":str(base),"base_manifest_sha256":sha(base/"biomes.txt"),
                  "base_report_sha256":sha(base/"bank-report.json"),"manifest_sha256":sha(manifest),
                  "content_sha256":hashlib.sha256(fingerprint.encode("ascii")).hexdigest(),
                  "role_count":len(rows),"distinct_models":len(names),"generated_roles":len(rows)-len(legacy),
                  "legacy_roles":legacy,"production_ready":False,
                  "new_candidates":reports,"runtime_sha256":digests}
        (candidate/"bank-report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
        candidate.rename(out)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base",type=Path,required=True)
    parser.add_argument("--native",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    result = assemble(args.base,args.native,args.out)
    print(args.out, result["manifest_sha256"], result["role_count"], result["distinct_models"])
