"""Verify/sync clean architectural `props.json` and `source.json` for `lunar_tube`.

`lunar_tube` is a clean pressurized lunar corridor (`2.14 m` clear walkable deck with
built-in CAD wall telemetry panels, emergency life-support lockers, and continuous
brushed-titanium handrails — zero loose floor furniture blocking the corridor).
This stage keeps exact 3-stage pipeline parity (`build` -> `assemble` -> `check`)
and updates `props.json` + `source.json` fingerprints cleanly.

Usage:
  blender -b -t 6 <out>/master.blend --python-exit-code 1 -P tools/city/assemble_lunar_tube.py -- \
      --arch G:/ExoluneAssets/lune-aaa-2026-12-19/models/lunar_tube
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_lunar_tube as blt


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arch", type=Path, required=True)
    p.add_argument("--prop-bank", type=Path, default=blt.PREPARED_BANK_DEFAULT)
    a = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

    arch = a.arch.resolve()
    source_path = arch / "source.json"
    if not source_path.is_file():
        raise FileNotFoundError(f"Missing {source_path}; run build_lunar_tube.py first")

    props_path = arch / "props.json"
    props_doc = {
        "id": "lunar_tube",
        "prop_bank": str(a.prop_bank),
        "placements": [],
        "models": {},
    }
    props_path.write_text(json.dumps(props_doc, indent=2) + "\n", encoding="utf8")

    source = json.loads(source_path.read_text(encoding="utf8"))
    source["props"] = str(props_path)
    source["props_sha256"] = sha256_file(props_path)
    tools = source.setdefault("tools", {})
    tools[Path(__file__).name] = sha256_file(Path(__file__))
    source_path.write_text(json.dumps(source, indent=2) + "\n", encoding="utf8")
    print(f"ASSEMBLED lunar_tube (clean architectural corridor, 0 loose floor props) -> {props_path}", flush=True)


if __name__ == "__main__":
    main()
