"""Rebuild 1..N furnished architectural sources into an exact, previously reviewed local city.

Generalizes tools/city/deliver_furnished.py to accept --arch repeatedly (e.g.
patio_house, shell_duplex, shell_tall) while preserving shell_house V10 and all
other unchanged city masters byte-for-byte from --base.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


HERE = Path(__file__).resolve().parent
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
DEFAULT_ATLAS_SEED = Path(r"E:\ExoluneAssets\maison-aaa-2026-12-12\cache")


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check(path: Path, expected: str):
    if not path.is_file():
        raise FileNotFoundError(f"Missing required source file: {path}")
    actual = digest(path)
    if actual != expected:
        raise ValueError(f"Source hash mismatch at {path}: expected {expected}, got {actual}")


def run(*args):
    print("Running", *[str(a) for a in args], flush=True)
    subprocess.run([str(a) for a in args], check=True)


def seed_directory(src: Path, dst: Path, pattern: str, skip_stems: set[str] | None = None):
    """Copy or hardlink cached files into dst when missing (never overwrites existing files)."""
    if not src or not src.is_dir():
        return 0
    dst.mkdir(parents=True, exist_ok=True)
    copied = 0
    skip = skip_stems or set()
    for item in src.glob(pattern):
        if item.stem in skip:
            continue
        target = dst / item.name
        if target.exists():
            continue
        try:
            shutil.copy2(item, target)
            copied += 1
        except OSError as exc:
            print(f"Warning: could not seed {item.name}: {exc}", flush=True)
    return copied


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True, help="Reviewed base delivery dir (e.g. v10/livraison)")
    parser.add_argument("--arch", type=Path, action="append", default=[], help="Furnished walkable arch replacement folder (repeatable)")
    parser.add_argument("--exterior", type=Path, action="append", default=[], help="Exterior AAA model replacement folder (repeatable; no interior lightmap/collision required)")
    parser.add_argument("--repack-materials", action="store_true", help="Allow repacking materials/bank even without model replacements (e.g. ground PBR update)")
    parser.add_argument("--out", type=Path, required=True, help="Output delivery folder (separate from --base)")
    parser.add_argument("--blender", type=Path, default=DEFAULT_BLENDER)
    parser.add_argument("--atlas-cache", type=Path, help="BC1/BC5 atlas mip cache directory")
    parser.add_argument("--atlas-seed", type=Path, default=DEFAULT_ATLAS_SEED, help="Optional existing atlas cache to seed from")
    parser.add_argument("--no-seed-cook-cache", action="store_true", help="Do not pre-seed unchanged cook-cache entries from --base")
    parser.add_argument("--jobs", type=int, default=4, help="Parallel placement seeds in validate.py")
    parser.add_argument("--blender-threads", type=int, default=6)
    parser.add_argument("--tool-dir", type=Path, action="append", default=[], help="Extra tools/city dirs for verifying unmerged worker script hashes")
    parser.add_argument("--skip-validate", action="store_true", help="Skip 4-seed validate.py during rapid test cooks")
    parser.add_argument("--check-scale", action="store_true", help="Record human-scale height/footprint/furniture summary in provenance.json")
    a = parser.parse_args()

    tool_dirs = [p.resolve() for p in a.tool_dir] + [HERE]
    # Also allow read-only hash lookup of worker-owned scripts in sibling swarm worktrees before merge.
    wt_root = HERE.parents[2]
    if wt_root.is_dir():
        for sibling in sorted(wt_root.iterdir()):
            cand = sibling / "tools" / "city"
            if cand.is_dir() and cand.resolve() not in tool_dirs:
                tool_dirs.append(cand.resolve())

    base = a.base.resolve()
    out = a.out.resolve()
    arches = [p.resolve() for p in (a.arch or [])]
    exteriors = [p.resolve() for p in (a.exterior or [])]
    if not arches and not exteriors and not a.repack_materials:
        raise ValueError("Provide at least one --arch, --exterior, or --repack-materials")
    if base == out or out.is_relative_to(base):
        raise ValueError("Keep the original delivery separate from --out")

    bank = out / "bank"
    original = base / "bank"
    original_layout = read(original / "layout.json")
    original_library = read(original / "library.json")
    terrain = Path(original_layout["terrain_source"])
    check(terrain, original_layout["terrain_sha256"])

    recipe = read(base / "recipe.json")
    override = read(base / "overrides.json")
    base_models_by_id = {m["id"]: m for m in original_library["models"]}

    # Non-prop city models in base
    expected = {
        m["id"]: m["source_sha256"]
        for m in original_library["models"]
        if m["kind"] != "interior_prop"
    }
    if set(expected) != set(override) or set(override) != {r["id"] for r in recipe["assets"]}:
        raise ValueError("Incomplete base recipe or overrides")

    # Verify EVERY existing base master before applying replacements
    for name, path in override.items():
        check(Path(path), expected[name])

    # Snapshot all preserved furnished houses baseline (shell_house, patio_house, shell_duplex, shell_tall)
    base_shell_house = base_models_by_id.get("shell_house")
    preserved_furnished_baselines = {
        mid: base_models_by_id[mid]
        for mid in ("shell_house", "patio_house", "shell_duplex", "shell_tall")
        if mid in base_models_by_id
    }

    replacements = {}
    all_inputs = [(p, False) for p in arches] + [(p, True) for p in exteriors]
    for arch, is_exterior in all_inputs:
        source_json = arch / "source.json"
        proposed = read(source_json)
        key = proposed["id"]
        if key in replacements:
            raise ValueError(f"Duplicate replacement for {key}")
        if key not in expected:
            raise ValueError(f"Unknown model id {key} not present in base city")

        if is_exterior:
            if not proposed.get("aaa_exterior"):
                raise ValueError(f"{key}: expected aaa_exterior=true in source.json")
            for role in ("tripo_source",):
                if role not in proposed or (role + "_sha256") not in proposed:
                    raise ValueError(f"{key}: missing {role} or {role}_sha256 in source.json")
                check(Path(proposed[role]), proposed[role + "_sha256"])
            check(arch / "master.glb", proposed["master_sha256"])
            blend_sha = proposed.get("blend_sha256")
            if blend_sha:
                check(arch / "model.blend", blend_sha)
            if proposed.get("props"):
                check(Path(proposed["props"]), proposed["props_sha256"])
            if proposed.get("collision"):
                check(Path(proposed["collision"]), proposed["collision_sha256"])
            if proposed.get("lightmap"):
                check(Path(proposed["lightmap"]), proposed["lightmap_sha256"])
        else:
            if not proposed.get("furnished_contacts"):
                raise ValueError(f"{key}: expected an assembled, contact-baked replacement (missing furnished_contacts)")
            for role in ("tripo_source", "props", "collision", "lightmap"):
                if role not in proposed or (role + "_sha256") not in proposed:
                    raise ValueError(f"{key}: missing {role} or {role}_sha256 in source.json")
                check(Path(proposed[role]), proposed[role + "_sha256"])
            check(arch / "master.glb", proposed["master_sha256"])
            blend_sha = proposed["furnished_contacts"].get("blend_sha256")
            if not blend_sha:
                raise ValueError(f"{key}: missing furnished_contacts.blend_sha256")
            check(arch / "maison.blend", blend_sha)

        tools_map = proposed.get("tools") or {}
        if not tools_map:
            raise ValueError(f"{key}: source.json has empty tools fingerprint map")
        for filename, sha in tools_map.items():
            candidates = [d / filename for d in tool_dirs if (d / filename).is_file()]
            if not candidates:
                raise FileNotFoundError(f"{key}: tool {filename} not found in {[str(d) for d in tool_dirs]}")
            matched = next((c for c in candidates if digest(c) == sha), None)
            if matched is None:
                found = {str(c): digest(c) for c in candidates}
                raise ValueError(f"{key}: tool hash mismatch for {filename}: expected {sha}, found {found}")

        old_source_path = Path(override[key]).parent / "source.json"
        old = read(old_source_path)
        old_draft = old.get("tripo_source_sha256") or old.get("draft_sha256")
        if not old_draft:
            raise ValueError(f"{key}: legacy source.json has neither tripo_source_sha256 nor draft_sha256")
        if old_draft != proposed["tripo_source_sha256"]:
            raise ValueError(
                f"{key}: replacement draft mismatch (base={old_draft}, proposed={proposed['tripo_source_sha256']})"
            )

        expected[key] = proposed["master_sha256"]
        override[key] = str(arch / "master.glb")
        updated = next(asset for asset in recipe["assets"] if asset["id"] == key)
        lo, hi = proposed["bounds_z_up"]
        updated.update(
            width=hi[0] - lo[0],
            depth=hi[1] - lo[1],
            height=hi[2] - lo[2],
            generated_source_sha256=expected[key],
        )
        replacements[key] = dict(
            arch=str(arch),
            mode="exterior" if is_exterior else "furnished",
            draft_sha256=proposed["tripo_source_sha256"],
            source_sha256=digest(source_json),
            master_sha256=proposed["master_sha256"],
            width_m=round(hi[0] - lo[0], 3),
            depth_m=round(hi[1] - lo[1], 3),
            height_m=round(hi[2] - lo[2], 3),
            bounds_z_up=proposed["bounds_z_up"],
            proposed=proposed,
        )

    recipe["reference_files"] = [s.replace("\ufffd\xa0", "à") for s in recipe.get("reference_files", [])]

    # Collect & verify ALL prop dependencies across EVERY furnished building in the unified city
    # (both preserved furnished models like shell_house V10 AND all new --arch replacements!).
    furnished_specs = {}
    preserved_prop_updates = {}
    sources_bank = None
    # Verify new --arch replacements first (strict match against props.json models),
    # then preserved base furnished buildings (allowing refreshed shared prop-bank files
    # such as procedural garden_* props updated after --base was cooked).
    ordered_assets = [a_item for a_item in recipe["assets"] if a_item["id"] in replacements] + [
        a_item for a_item in recipe["assets"] if a_item["id"] not in replacements
    ]
    for asset in ordered_assets:
        mid = asset["id"]
        is_replacement = mid in replacements
        master_path = Path(override[mid])
        smeta_path = master_path.parent / "source.json"
        if not smeta_path.is_file():
            continue
        smeta = read(smeta_path)
        if not smeta.get("props"):
            continue
        props_path = Path(smeta["props"])
        if smeta.get("props_sha256"):
            check(props_path, smeta["props_sha256"])
        props_doc = read(props_path)
        pbank = Path(props_doc["prop_bank"])
        if sources_bank is None:
            sources_bank = pbank
        for item in props_doc.get("placements", []):
            name = item["prop"]
            prop_id = "prop_" + name
            path = pbank / name / "master.glb"
            record = props_doc["models"][name]
            sha = record["master_sha256"]
            if is_replacement:
                if prop_id in expected:
                    if expected[prop_id] != sha:
                        raise ValueError(f"Conflicting prop hash for {name} across replacement buildings")
                else:
                    check(path, sha)
                    check(path.parent / "source.json", record["source_sha256"])
                    expected[prop_id] = sha
            else:
                if prop_id not in expected:
                    disk_sha = digest(path)
                    if disk_sha != sha:
                        pmeta = read(path.parent / "source.json")
                        if pmeta.get("master_sha256") and pmeta["master_sha256"] != disk_sha:
                            raise ValueError(f"Corrupted prop on disk: {path}")
                        preserved_prop_updates[name] = dict(base_props_sha256=sha, disk_sha256=disk_sha)
                        print(f"Note: preserved prop {name} refreshed on disk ({sha[:10]} -> {disk_sha[:10]})", flush=True)
                    else:
                        check(path.parent / "source.json", record["source_sha256"])
                    expected[prop_id] = disk_sha
        col_walk = col_wall = 0
        if smeta.get("collision"):
            col_path = Path(smeta["collision"])
            if smeta.get("collision_sha256"):
                check(col_path, smeta["collision_sha256"])
            col_doc = read(col_path)
            col_walk = len(col_doc.get("walk_triangles", []))
            col_wall = len(col_doc.get("wall_triangles", []))
        door_count = 0
        if smeta.get("doors"):
            doors_path = Path(smeta["doors"])
            if smeta.get("doors_sha256"):
                check(doors_path, smeta["doors_sha256"])
            doors_doc = read(doors_path)
            for ditem in doors_doc.get("doors", []):
                door_id = f"door_{mid}_{ditem['id']}"
                dglb = Path(ditem["glb"])
                if ditem.get("glb_sha256"):
                    check(dglb, ditem["glb_sha256"])
                    expected[door_id] = ditem["glb_sha256"]
                else:
                    expected[door_id] = digest(dglb)
                door_count += 1
        furnished_specs[mid] = dict(
            prop_instances=len(props_doc.get("placements", [])),
            has_collision=bool(smeta.get("collision")),
            walk_triangles=col_walk,
            wall_triangles=col_wall,
            doors=door_count,
            master_sha256=smeta["master_sha256"],
        )

    if sources_bank is None:
        raise ValueError("No furnished building with props found")

    bank.mkdir(parents=True, exist_ok=True)
    write(out / "recipe.json", recipe)
    write(out / "overrides.json", override)
    write(bank / "overrides.json", override)

    # Seed atlas cache from E:\ExoluneAssets\maison-aaa-2026-12-12\cache if present
    if a.atlas_cache and a.atlas_seed and a.atlas_seed.is_dir():
        seeded_bc = seed_directory(a.atlas_seed, a.atlas_cache, "*.bc")
        if seeded_bc:
            print(f"Seeded {seeded_bc} BC1/BC5 atlas files into {a.atlas_cache}", flush=True)

    # Seed cook-cache for unchanged models from base/bank/cook-cache (cook.py validates full SHA signature)
    if not a.no_seed_cook_cache:
        base_cc = original / "cook-cache"
        dst_cc = bank / "cook-cache"
        seeded_npz = seed_directory(base_cc, dst_cc, "*.npz", skip_stems=set(replacements))
        seeded_js = seed_directory(base_cc, dst_cc, "*.json", skip_stems=set(replacements))
        if seeded_npz or seeded_js:
            print(f"Seeded {seeded_npz} npz / {seeded_js} json unchanged cook-cache entries from {base_cc}", flush=True)

    shared = ["--recipe", out / "recipe.json", "--sources", sources_bank, "--out", bank]
    cache_args = ["--atlas-cache", a.atlas_cache] if a.atlas_cache else []
    run(sys.executable, "-u", HERE / "materials.py", *shared, "--overrides", bank / "overrides.json", *cache_args)
    run(
        a.blender, "-b", "-t", str(a.blender_threads), "--factory-startup", "--python-exit-code", "1",
        "-P", HERE / "cook.py", "--", *shared,
    )

    cooked_lib = read(bank / "library.json")
    models = cooked_lib["models"]
    actual = {m["id"]: m["source_sha256"] for m in models}
    if expected != actual:
        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        diff = [k for k in set(expected) & set(actual) if expected[k] != actual[k]]
        raise ValueError(f"Master mismatch during cooking: missing={missing}, extra={extra}, diff={diff}")

    cooked_by_id = {m["id"]: m for m in models}
    furnished_summary = {}
    for mid, spec in furnished_specs.items():
        m = cooked_by_id[mid]
        if len(m["levels"]) != 5:
            raise ValueError(f"{mid}: expected 5 LODs, got {len(m['levels'])}")
        if m["prop_instances"] != spec["prop_instances"]:
            raise ValueError(f"{mid}: prop instance mismatch ({m['prop_instances']} vs {spec['prop_instances']})")
        if m["walk_triangles"] != spec["walk_triangles"] or m["wall_triangles"] != spec["wall_triangles"]:
            raise ValueError(f"{mid}: collision triangle count mismatch")
        if spec["has_collision"] and (m["walk_triangles"] == 0 or m["wall_triangles"] == 0):
            raise ValueError(f"{mid}: empty walk or wall collision mesh")
        furnished_summary[mid] = dict(
            master_sha256=m["source_sha256"],
            props=m["prop_instances"],
            doors=spec.get("doors", 0),
            walk_triangles=m["walk_triangles"],
            wall_triangles=m["wall_triangles"],
            levels=[lvl["triangles"] for lvl in m["levels"]],
        )

    # Guarantee every preserved AAA house baseline is 100% intact when not in replacements
    shell_preserved = False
    preserved_houses_verified = []
    for hid, base_m in preserved_furnished_baselines.items():
        if hid in replacements:
            continue
        cur_m = cooked_by_id[hid]
        if (
            cur_m["source_sha256"] != base_m["source_sha256"]
            or cur_m["prop_instances"] != base_m["prop_instances"]
            or cur_m["walk_triangles"] != base_m["walk_triangles"]
            or cur_m["wall_triangles"] != base_m["wall_triangles"]
            or [x["triangles"] for x in cur_m["levels"]] != [x["triangles"] for x in base_m["levels"]]
        ):
            raise ValueError(f"{hid} baseline regressed during batch cook!")
        preserved_houses_verified.append(hid)
        if hid == "shell_house":
            shell_preserved = True
    if preserved_houses_verified:
        print(f"Verified preserved AAA house baseline(s) 100% intact: {preserved_houses_verified}", flush=True)

    site_args = ["--terrain", terrain, "--library", bank / "library.json"]
    val_digest = None
    val_seeds = []
    if a.skip_validate:
        run(sys.executable, "-u", HERE / "layout.py", *site_args, "--seed", str(original_layout["seed"]), "--out", bank)
    else:
        with subprocess.Popen(
            [sys.executable, "-u", str(HERE / "layout.py"), *(str(x) for x in site_args),
             "--seed", str(original_layout["seed"]), "--out", str(bank)]
        ) as layout_proc:
            run(
                sys.executable, "-u", HERE / "validate.py", *site_args,
                "--jobs", str(a.jobs), "--recipe", out / "recipe.json", "--out", bank / "validation.json",
            )
            if layout_proc.wait():
                raise RuntimeError("Site planning (layout.py) failed")
        val_digest = digest(bank / "validation.json")
        val_seeds = read(bank / "validation.json").get("seeds", [])

    human_scale = None
    if a.check_scale:
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        import check_batch_walk
        scale_ids = [mid for mid in replacements if mid in furnished_specs]
        human_scale = check_batch_walk.audit_human_scale(bank, override, scale_ids)
        print(
            f"Human-scale summary ({len(scale_ids)} furnished replacement(s)): "
            f"{'PASS' if human_scale['passed'] else 'FAIL'}",
            flush=True,
        )

    write(
        out / "provenance.json",
        dict(
            base=str(base),
            base_library=digest(original / "library.json"),
            bank=str(bank),
            replacements={
                k: {fk: fv for fk, fv in v.items() if fk != "proposed"}
                for k, v in replacements.items()
            },
            shell_house_v10_preserved=shell_preserved,
            preserved_prop_bank_updates=preserved_prop_updates,
            unchanged_city_masters=len(override) - len(replacements),
            furnished_models=furnished_summary,
            human_scale=human_scale,
            masters=actual,
            files={p.name: digest(p) for p in sorted(bank.glob("*.bin"))},
            validation=val_digest,
            validation_seeds=val_seeds,
            runner=digest(Path(__file__)),
            art_accepted=False,
            performance_accepted=False,
        ),
    )
    print(f"Batch delivery complete: {out / 'provenance.json'}", flush=True)


if __name__ == "__main__":
    main()
