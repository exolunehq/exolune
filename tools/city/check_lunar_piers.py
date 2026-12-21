"""Walk both ways between the lunar terminal and each V9 airlock and boarding deck."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

from check_batch_walk import compile_probe


def checks(layout):
    def sites(name):
        return [s for s in layout["instances"] if s["id"] == name]

    lines = []
    def add(*parts):
        lines.append(" ".join(map(str, parts)))

    pads = sites("lunar_landing_pad")
    if len(pads) != 3:
        raise ValueError("Expected the three-pad lunar port")
    tubes = [s for s in sites("lunar_tube")
             if s.get("district") != "campus" and abs(s["yaw"] - pads[0]["yaw"]) < .01]
    hub = tubes[1]["position"]
    pitch = math.dist(tubes[0]["position"], hub)
    half = pitch / 2
    hx, hy, base = hub
    deck = 2.4823
    for i, pad in enumerate(pads):
        px, py, pz = pad["position"]
        top = min(base, pz) + 5.15
        lock = py + 19.49
        # Independent witnesses in the released bank. The east route
        # passes outside the cargo gantry and back in front of the pad.
        way = [(hx, -90, base + .64), (hx, hy, base + .76)]
        gates = layout.get("concourse", {}).get("gates")
        if gates:
            nodes = gates[i]
            if layout["instances"][nodes[-1]] != pad:
                raise ValueError(f"Gate {i} ends on another deck")
            entry = [layout["instances"][j]["position"] for j in nodes[:-1]]
            way = [(hx, -90, base + .64)]
            if i:
                # Walk from the transverse terminal gallery to the correct
                # socket before following the splayed arm towards the pad.
                way.append((hx, -90, base + .76))
            way.extend((x, y, z + .76) for x, y, z in entry)
        elif abs(px - hx) > .05:
            side = math.copysign(1, px - hx)
            lane = px if side < 0 else px + pitch
            way += [(hx + side * half, hy, base + .76),
                    (lane - side * half, hy, top + .76),
                    (lane, hy, top + .76)]
            if side > 0:
                turn = lock + 4 * pitch
                way += [(lane, turn, top + .76), (px, turn, top + .76)]
            way.append((px, way[-1][1] - half, top + .76))
        c, s = math.cos(pad["yaw"]), math.sin(pad["yaw"])
        way.append((px + c*19.49, py + s*19.49, pz + .76))

        axis = []
        for a, b in zip(way, way[1:]):
            n = math.ceil(math.dist(a, b) / 5)
            for k in range(n):
                x, y, z = (u + (v-u)*k/n for u, v in zip(a, b))
                axis.append((c*(x-px)+s*(y-py), c*(y-py)-s*(x-px), z - pz))
        add("SITE lunar_landing_pad")
        add("BARRIERS 3")
        add("drum -11 0 2.482 -17 0 2.482")
        add("wall 17 0 .76 17 3 .76")
        add("tube 26 0 .76 26 -3 .76")
        add("DOORS 2")
        add("outer 19.8 0 .76 17.4 0 .76")
        add("inner 17.0 0 .76 14.5 0 .76")
        add("ROUTES 2")
        berth = min(sites("civil_shuttle"), key=lambda s: math.dist(s["position"], pad["position"]))
        for side in (-1, 1):
            points = axis + [(19.49, 0, .76), (17, 0, .76), (13.90, 0, .76)]
            for deg in range(8, 72, 5):
                a = math.radians(deg*side)
                z = .76 + (deck-.76)*max(0, min(1, (deg-9)/58))
                points.append((13.9*math.cos(a), 13.9*math.sin(a), z))
            a = math.radians(71*side)
            points.append((13.9*math.cos(a), 13.9*math.sin(a), deck))
            points.append((12.2*math.cos(a), 12.2*math.sin(a), deck))
            rear = berth["yaw"] - pad["yaw"] + math.pi*side
            for k in range(13):
                angle = a + (rear - a)*k/12
                points.append((10.6*math.cos(angle), 10.6*math.sin(angle), deck))
            points.append((6.3*math.cos(rear), 6.3*math.sin(rear), deck))
            add("to_V9_%+d" % side, len(points), 0, 0)
            for p in points:
                add(*p)
        add("INSTANCES 1")
        add(i, 0, 0, 0)
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("--terrain", type=Path)
    args = parser.parse_args()
    layout = json.loads((args.bank / "layout.json").read_text(encoding="utf-8"))
    terrain = args.terrain or Path(layout["terrain_source"])
    library = json.loads((args.bank / "library.json").read_text(encoding="utf-8"))
    for path, digest in ((terrain, layout["terrain_sha256"]),
                         (args.bank / "scene.bin", layout["scene_sha256"]),
                         (args.bank / "library.bin", library["library_sha256"]),
                         (args.bank / "doors.bin", library["doors_sha256"])):
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Different source for {path.name}")
    with tempfile.TemporaryDirectory() as work:
        probe = compile_probe(Path(work))
        subprocess.run([probe, args.bank, terrain, "0"], input=checks(layout), text=True, check=True)


if __name__ == "__main__":
    main()
