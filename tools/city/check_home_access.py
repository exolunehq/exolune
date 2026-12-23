"""Exercise the furnished loft and its actual city doors, in both directions."""
from pathlib import Path
import argparse
import json
import math
import struct
import subprocess
import tempfile

from check_batch_walk import compile_probe, shell_house_default_spec, ROOT


def protocol(bank, layout):
    # The placement order in an editor's layout can predate the shipping scene.
    with (bank / "scene.bin").open("rb") as stream:
        magic, version, _, lat, lon, count = struct.unpack("<8s2I2dI", stream.read(36))
        assert magic == b"CITYSCN1" and version in (4, 5)
        assert [lat, lon] == layout["anchor"]
        stream.seek(64 + 8192)
        placements = list(struct.iter_unpack("<I5f", stream.read(24 * count)))
        model = next(p["model"] for p in layout["instances"] if p["id"] == "shell_house")
        homes = [(x, y) for mid, x, y, *_ in placements if mid == model]
    # Include the morning departure and two independent plots with different yaw.
    ids = sorted({0, len(homes) - 1, min(range(len(homes)), key=lambda i:
                  math.dist(homes[i], (-335.67, -667.49)))})
    print(f"Testing {len(homes)} houses, walking plots {ids}", flush=True)
    spec = shell_house_default_spec()
    rows = ["SITE shell_house", "BARRIERS 5"]
    for b in spec["barriers"]:
        rows.append(" ".join(map(str, [b["name"], *b["from"], *b["to"]])))
    rows.extend(["spindle 1.63 2.4 2.44 0.95 2.4 2.44",
                 "landing_return 0.95 1.70 3.935 0.10 1.70 3.935"])
    # The segment reaches the centre of the jamb from either face.
    rows.append("DOORS 6")
    u = math.cos(math.radians(12))
    v = math.sin(math.radians(12))

    def point(depth, offset=0):
        return [2.42 + u*offset + v*depth, -.45 - v*offset + u*depth, .6]

    for side in (-1, 1):
        for offset in (-.20, 0, .20):
            rows.append(" ".join(map(str, [f"leaf_{side}_{offset}", *point(side, offset), *point(-side, offset)])))
    routes = [(rt["name"], rt["points"]) for rt in spec["routes"]]
    routes.append(("entry", [point(d) for d in (-1.9, -.9, 0, .92)]))
    # Reach the stair from the real door and take the same route back.
    approach = [point(d) for d in (-1.9, -.9, 0, .85)]
    approach.extend([[1.63, .82, .6], [.94, 1.02, .60], [.43, 1.05, .6]])
    routes.append(("bedroom", approach + spec["routes"][1]["points"][20:]))
    # Exercise both faces of the entry on every other placement as well.
    others = sorted(set(range(len(homes))) - set(ids))
    door_only = rows + ["ROUTES 0", f"INSTANCES {len(others)}"]
    door_only.extend(f"{i} 0 0 0" for i in others)
    rows.append(f"ROUTES {len(routes)}")
    for name, points in routes:
        rows.append(f"{name} {len(points)} 0 0")
        rows.extend(" ".join(map(str, xyz)) for xyz in points)
    rows.append(f"INSTANCES {len(ids)}")
    rows.extend(f"{i} 0 0 0" for i in ids)
    rows.extend(door_only)
    # Derive the remaining entrances and sliding bays from the actual door stream.
    data = (bank / "doors.bin").read_bytes()
    magic, version, count = struct.unpack_from("<8sII", data)
    assert magic == b"CITYDOR1" and version == 1
    leaves = list(struct.iter_unpack("<3I18f", data[16:]))
    assert len(leaves) == count
    for name in ("patio_house", "shell_duplex", "shell_tall"):
        model = next(p["model"] for p in layout["instances"] if p["id"] == name)
        tests = []
        for leaf in leaves:
            if leaf[0] != model:
                continue
            ax, ay, bx, by, z = leaf[11:16]
            cx, cy = (ax + bx)/2, (ay + by)/2
            d = .66/math.hypot(ax-bx, ay-by)
            dx, dy = d*(ay-by), d*(bx-ax)
            for sign in (-1, 1):
                tests.append(f"leaf_{leaf[1]}_{sign} {cx+sign*dx} {cy+sign*dy} {z} "
                             f"{cx-sign*dx} {cy-sign*dy} {z}")
        n = sum(p[0] == model for p in placements)
        assert n and tests
        rows.extend([f"SITE {name}", "BARRIERS 0", f"DOORS {len(tests)}", *tests,
                     "ROUTES 0", f"INSTANCES {n}"])
        rows.extend(f"{i} 0 0 0" for i in range(n))
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path, nargs="?", default=ROOT / "assets/banks/ville")
    bank = parser.parse_args().bank.resolve()
    layout = json.loads((bank / "layout.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as work:
        probe = compile_probe(Path(work))
        subprocess.run([probe, bank, layout["terrain_source"]], input=protocol(bank, layout), text=True, check=True)
