"""Traverse the native spaceport with the production walker, without a GPU.

python tools/city/check_spaceport_walk.py BANK [--lunar assets/banks/spatioport]
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

from check_batch_walk import compile_probe, parse_output


def site(layout, model, routes, barriers, step, error):
    """Local witnesses, applied to every placement at its own position and yaw."""
    count = sum(p["id"] == model for p in layout["instances"])
    if not count:
        raise ValueError(f"No {model} in scene")
    lines = [f"SITE {model}", f"BARRIERS {len(barriers)}"]
    for name, points in barriers.items():
        lines.append(name + " " + " ".join(str(x) for p in points for x in p))
    lines += ["DOORS 0", f"ROUTES {len(routes)}"]
    for name, points in routes.items():
        # A waypoint may take at most four seconds at 1.5 m/s.
        walk = [points[0]]
        for a, b in zip(points, points[1:]):
            n = max(1, math.ceil(math.dist(a, b) / 4))
            for k in range(1, n + 1):
                walk.append(tuple(x + (y - x) * k / n for x, y in zip(a, b)))
        lines.append(f"{name} {len(walk)} 0 0")
        lines.extend(" ".join(map(str, p)) for p in walk)
    lines += [f"INSTANCES {count}"] + [f"{i} 0 0 0" for i in range(count)]
    return "\n".join(lines) + "\n", (2 * count * len(routes), step, error)


def in_frame(source, target, point):
    """Transform a witness between two placed models."""
    x, y, z = point
    c, s = math.cos(source["yaw"]), math.sin(source["yaw"])
    dx, dy, dz = (a - b for a, b in zip(source["position"], target["position"]))
    u, v = dx + c * x - s * y, dy + s * x + c * y
    c, s = math.cos(target["yaw"]), math.sin(target["yaw"])
    return c * u + s * v, c * v - s * u, dz + z


def witnesses(layout, lunar):
    if lunar:
        # The older lunar bank has a separate deck without pedestrian stairs.
        return [site(layout, "lunar_landing_pad", {
            "west": [(-10, -2, 2.48), (-10, 2, 2.48)],
            "east": [(10, -2, 2.48), (10, 2, 2.48)],
        }, {
            "hull": [(0, 6, 2.48), (0, 0, 2.48)],
            "rim": [(-10, 0, 2.48), (-20, 0, 2.48)],
        }, .05, .05)]

    deck = 2.2116
    stairs = {
        f"stair_{side}_{lane}": [(side * x, lane, z) for x, z in
            ((18, .03), (16, .03), (13.62, 1.021), (11, deck), (9, deck))]
        for side in (-1, 1) for lane in (-1.7, 0, 1.7)
    }
    walls = {
        "north": [(0, 16, .03), (0, 8, .03)],
        "south": [(0, -16, .03), (0, -8, .03)],
        "rim": [(0, 8, deck), (0, 16, deck)],
    }
    # Pass through the empty corners of the old shuttle box. The fuselage
    # itself must still block the walker at the nose and on the flank.
    cabin = {
        f"flank_{side}": [(x, side * 3.7, 0) for x in (-8.75, -3, 1)]
        for side in (-1, 1)
    }
    hull = {"body": [(0, 6, 0), (0, 0, 0)], "nose": [(-8.8, 0, 0), (-5, 0, 0)]}
    terminal = next(p for p in layout["instances"] if p["id"] == "space_terminal")
    pad = min((p for p in layout["instances"] if p["id"] == "landing_pad"),
              key=lambda p: math.dist(terminal["position"], p["position"]))
    approach = [(0, -10, .24), (0, -13, .24), (0, -16, 0)]
    approach += [in_frame(pad, terminal, p) for p in stairs["stair_-1_0"]]
    ship = min((p for p in layout["instances"] if p["id"] == "civil_shuttle"),
               key=lambda p: math.dist(pad["position"], p["position"]))
    side = math.copysign(3.7, in_frame(terminal, ship, approach[-1])[1])
    approach += [in_frame(ship, terminal, (x, side, 0)) for x in (-7, 1)]
    return [
        site(layout, "landing_pad", stairs, walls, .175, .02),
        site(layout, "civil_shuttle", cabin, hull, .02, .02),
        # The straight walk from the hall includes a 21 cm plaza curb.
        site(layout, "space_terminal", {"hall_to_ship": approach}, {}, .215, .02),
    ]


def audit(probe, bank, lunar):
    layout = json.loads((bank / "layout.json").read_text(encoding="utf8"))
    terrain = Path(layout["terrain_source"])
    for path, key in ((bank / "scene.bin", "scene_sha256"), (terrain, "terrain_sha256")):
        if key in layout and hashlib.sha256(path.read_bytes()).hexdigest() != layout[key]:
            raise ValueError(f"Different source for {path.name}")
    sites = witnesses(layout, lunar)
    args = [probe, bank, terrain] + (["0"] if lunar else [])
    result = subprocess.run(args, input="".join(text for text, _ in sites), capture_output=True, text=True)
    print(result.stdout, end="")
    if result.returncode:
        raise RuntimeError(result.stderr or "Spaceport walk failed")
    models = parse_output(result.stdout, {})["models"]
    if len(models) != len(sites):
        raise ValueError("Incomplete spaceport audit")
    for model, (_, (count, step, error)) in zip(models, sites):
        if not model["passed"] or model["routes_passed"] != count:
            raise ValueError(f"Missing routes for {model['id']}")
        for row in model["routes"]:
            if row["max_step_m"] > step or row["max_z_err_m"] > error:
                raise ValueError(f"Incorrect support for {model['id']}: {row}")
    return models


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--lunar", type=Path)
    parser.add_argument("--scratch", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=args.scratch) as work:
        probe = compile_probe(Path(work))
        report = audit(probe, args.bank.resolve(), False)
        if args.lunar:
            report += audit(probe, args.lunar.resolve(), True)
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(f"Spaceport routes passed: {sum(m['routes_passed'] for m in report)}")
