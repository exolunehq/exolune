"""Assemble the planetary tree, shrub and ground-flora candidates into a complete external review bank."""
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
    "boreal_spruce": (0, 31, 63),
    "boreal_spruce_compact": (15, 32, 61),
    "boreal_spruce_windshaped": (14, 33, 62),
    "boreal_scots_pine": (34, 64),
    "dead_conifer_snag": (35, 65),
    "savanna_acacia": (51, 52),
    "temperate_birch": (18, 71),
    "tropical_palm": (84,),
    "tropical_tree_fern": (89,),
}
OPTIONAL_TREE_ROLES = {
    "dryland_olive": (19, 41, 43),
    "dryland_olive_compact": (42,),
    "savanna_bushwillow": (44, 53, 55),
    "savanna_bushwillow_windshaped": (45, 54),
}
SHRUB_ROLES = {
    "boreal_dwarf_birch": ("shrub_boreal_0", 0, (2, 36, 38, 40)),
    "boreal_bilberry_shrub": ("shrub_boreal_1", 0, (3, 37, 39)),
    "desert_creosote": ("shrub_desert_0", 1, (4, 46, 48, 50)),
    "desert_saltbush": ("shrub_desert_1", 1, (5, 47, 49)),
    "steppe_sagebrush": ("shrub_steppe_0", 2, (6, 56, 58, 60)),
    "steppe_caragana": ("shrub_steppe_1", 2, (7, 57, 59)),
    "montane_willow": ("shrub_montane_0", 3, (8, 66, 68, 70)),
    "montane_juniper": ("shrub_montane_1", 3, (9, 67, 69)),
    "temperate_shrub_hazel": ("temperate_shrub_hazel", 4, (10, 20, 76, 80)),
    "temperate_shrub_hazel_spreading": ("temperate_shrub_hazel_spreading", 4, (77,)),
    "temperate_shrub_dogwood": ("temperate_shrub_dogwood", 4, (11, 21, 78, 79)),
    "tropical_shrub_psychotria": ("tropical_shrub_psychotria", 5, (12, 86, 90)),
    "tropical_shrub_psychotria_compact": ("tropical_shrub_psychotria_compact", 5, (22, 88)),
    "tropical_shrub_piper": ("tropical_shrub_piper", 5, (13, 87)),
}
GROUND_FLORA_SLOTS = {
    "sorrel_wood_round": 23,
    "sorrel_wood_spread": 24,
    "grass_wood_arching": 25,
    "grass_meadow_upright": 26,
    "flower_wood_anemone": 27,
    "flower_wood_violet": 28,
    "fern_wood_arching": 29,
    "fern_wood_upright": 30,
}
PAYLOAD = ("mesh.bin", "material.bin", "lighting.bin", "impostor.bin", "impostor_light.bin", "form.bin", "lods.bin")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write_review_bank(base, out, header, rows, origins, reports, legacy, expected_runtime=None):
    """Snapshot the selected roles and verify immutable payloads before making the bank visible."""
    if out.exists():
        raise ValueError(f"Use a fresh bank directory: {out}")
    names = {row[0] for row in rows}
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        candidate = Path(temp) / "bank"
        candidate.mkdir()
        digests = {}
        for name in sorted(names):
            folder = candidate / name
            folder.mkdir()
            source = origins[name]
            digests[name] = {}
            for filename in PAYLOAD:
                src, dst = source / filename, folder / filename
                if not src.is_file():
                    if filename in ("mesh.bin", "impostor.bin", "lighting.bin"):
                        raise FileNotFoundError(src)
                    continue
                try:
                    os.link(src, dst)
                except OSError:
                    shutil.copyfile(src, dst)
                digest = sha(dst)
                if src.stat().st_dev != dst.stat().st_dev and sha(src) != digest:
                    raise ValueError(f"Payload changed during composition: {src}")
                digests[name][filename] = digest
            if name in reports and "runtime_sha256" in reports[name] and digests[name] != reports[name]["runtime_sha256"]:
                raise ValueError(f"Published catalogue differs from the audited cook: {name}")
            if expected_runtime is not None and digests[name] != expected_runtime[name]:
                raise ValueError(f"Unexpected runtime payload in the review bank: {name}")
        manifest = candidate / "biomes.txt"
        manifest.write_bytes((header + "\n" + "\n".join(" ".join(row) for row in rows) + "\n").encode("ascii"))
        checksums = {"biomes.txt": sha(manifest)}
        checksums.update({f"{name}/{file}": value for name, files in digests.items() for file, value in files.items()})
        fingerprint = "".join(f"{value}  {path}\n" for path, value in sorted(checksums.items()))
        report = {"base": str(base), "base_manifest_sha256": sha(base / "biomes.txt"),
                  "base_report_sha256": sha(base / "bank-report.json"), "manifest_sha256": sha(manifest),
                  "content_sha256": hashlib.sha256(fingerprint.encode("ascii")).hexdigest(),
                  "role_count": len(rows), "distinct_models": len(names), "generated_roles": len(rows) - len(legacy),
                  "legacy_roles": legacy, "production_ready": False,
                  "new_candidates": reports, "runtime_sha256": digests}
        (candidate / "bank-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        candidate.rename(out)
    return report


def assemble(base, native, out, ground_flora=None):
    base, native, out = base.resolve(), native.resolve(), out.resolve()
    if out.exists():
        raise ValueError(f"Use a fresh bank directory: {out}")
    inherited = read(base / "bank-report.json")
    header, *records = (base / "biomes.txt").read_text(encoding="ascii").splitlines()
    if header != "FOLBIO03 91" or len(records) != 91:
        raise ValueError("Expected the 91-role generated ground-flora catalogue")
    rows = [r.split() for r in records]
    original = {name: base / name for name, _, _ in rows}
    origins = dict(original)
    reports = {}
    replaced_legacy = set()

    tree_items = list(ROLES.items())
    for opt_name, opt_slots in OPTIONAL_TREE_ROLES.items():
        if (native / opt_name / "native-report.json").is_file():
            tree_items.append((opt_name, opt_slots))
            replaced_legacy.update({"game_broadleaf", "broadleaf_2", "broadleaf_3", "broadleaf_4", "broadleaf_5"})
    replaced_legacy.update({"game_fir", "fir_open", "fir_dense"})

    for name, slots in tree_items:
        folder = native / name
        report = read(folder / "native-report.json")
        source = Path(report["source"])
        topology = read(source.parent / "topology.json")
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
            rows[slot] = [name, kind, str(report["leaf_mask"])]
        origins[name] = folder / name
        reports[name] = {"roles": list(slots), "source": str(source), "source_sha256": source_hash,
                         "topology": str(source.parent / "topology.json"),
                         "cooker_report": str(folder / "native-report.json"),
                         "levels": [l["triangles"] for l in stream["levels"]],
                         "root_materials": roots, "runtime_sha256": {
                             key: value for key, value in stream["hashes"].items() if key in PAYLOAD}}

    # Replace legacy boreal/montane/steppe shrubs when audited native cooks are present.
    for name, (old_model, family, slots) in SHRUB_ROLES.items():
        folder = native / name
        if not (folder / "native-report.json").is_file():
            continue
        report = read(folder / "native-report.json")
        source = Path(report["source"])
        topology = read(source.parent / "topology.json")
        source_hash = sha(source)
        if report["name"] != name or report["shrub_family"] != family or source_hash != report["source_sha256"]:
            raise ValueError(f"Shrub cook differs from its source or family: {name}")
        if topology["source_sha256"] != source_hash or topology["suspect"]:
            raise ValueError(f"Unverified shrub topology: {name}")
        stream = assets(folder)
        levels = [l["triangles"] for l in stream["levels"]]
        if len(levels) != 7 or any(b >= a for a, b in zip(levels, levels[1:])):
            raise ValueError(f"Invalid shrub LOD chain for {name}: {levels}")
        for slot in slots:
            if rows[slot][1] != "2":
                raise ValueError(f"Expected shrub class for role {slot}")
            rows[slot] = [name, "2", str(report["leaf_mask"])]
        origins[name] = folder / name
        replaced_legacy.add(old_model)
        reports[name] = {"roles": list(slots), "replaces": old_model, "shrub_family": family,
                         "source": str(source), "source_sha256": source_hash,
                         "topology": str(source.parent / "topology.json"),
                         "cooker_report": str(folder / "native-report.json"),
                         "levels": levels, "runtime_sha256": {
                             key: value for key, value in stream["hashes"].items() if key in PAYLOAD}}

    # Update generated ground-flora herbs and flowers when provided.
    if ground_flora is not None:
        gf_dir = ground_flora.resolve()
        gf_report = read(gf_dir / "ground-flora-report.json")
        for name, slot in GROUND_FLORA_SLOTS.items():
            if name not in gf_report["models"]:
                continue
            entry = gf_report["models"][name]
            model_dir = gf_dir / name
            files = {f: sha(model_dir / f) for f in PAYLOAD if (model_dir / f).is_file()}
            for fname, digest in entry["files"].items():
                if fname in files and files[fname] != digest:
                    raise ValueError(f"Ground flora payload changed: {name}/{fname}")
            rows[slot] = [name, "2", str(entry["leaf_mask"])]
            origins[name] = model_dir
            reports[name] = {"roles": [slot], "triangles": entry["triangles"],
                             "script_sha256": gf_report["script_sha256"],
                             "runtime_sha256": files}

    if rows[73][0] != "oak_spreading" or rows[75][1] != "1":
        raise ValueError("Expected the temperate oak family of the base review")
    rows[75] = rows[73].copy()
    # Replace remaining legacy broadleaf fallbacks (1, 16, 17) with audited oak variants when dryland trees are present.
    if (native / "dryland_olive" / "native-report.json").is_file():
        rows[1] = rows[73].copy()
        rows[16] = rows[72].copy()
        rows[17] = rows[74].copy()
    names = {row[0] for row in rows}
    expected_retained = original.keys() - replaced_legacy
    if not expected_retained <= names:
        raise ValueError(f"A base model lost its last role: {expected_retained - names}")
    legacy = [entry for entry in inherited["legacy_roles"] if rows[entry["slot"]][0] == entry["model"]]
    return write_review_bank(base, out, header, rows, origins, reports, legacy)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ground-flora", type=Path, default=None)
    args = parser.parse_args()
    result = assemble(args.base, args.native, args.out, args.ground_flora)
    print(args.out, result["manifest_sha256"], result["role_count"], result["distinct_models"],
          "generated:", result["generated_roles"], "legacy:", len(result["legacy_roles"]))
