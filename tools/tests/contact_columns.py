"""Read live GPU flight and walking contacts at the two surveyed folds and an ordinary dry site."""
import argparse
import csv
import hashlib
import json
from multiprocessing.connection import Listener
import os
from pathlib import Path
import queue
import struct
import subprocess
import threading
import time
import uuid


SITES = {
    "inland": (-8.150816901, 126.173076547, [4029.185, 4028.8, 4029.4, 4029.8, 4030.2]),
    "coast": (-46.984941962, -32.983123003, [12.928, 11., 12., 14., 15., 16.]),
    "flat": (-11.04542, 50.06777, [28.5]),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def land(exe, request):
    if "MYPLANETENGINE_CONTACT_PROBE".encode("utf-16-le") not in exe.read_bytes():
        raise ValueError("Build the review executable with the contact exporter first.")
    name = "ExoluneContact-" + uuid.uuid4().hex
    env = {key: value for key, value in os.environ.items() if not key.startswith("MYPLANETENGINE_")}
    env.update(MYPLANETENGINE_CONTACT_PROBE=str(request), MYPLANETENGINE_FLIGHT_PIPE=name,
               MYPLANETENGINE_SEED="0", MYPLANETENGINE_EROSION_MODE="2", MYPLANETENGINE_NO_PLANTS="1",
               MYPLANETENGINE_RESOLUTION="320 180", MYPLANETENGINE_FULLSCREEN="0", MYPLANETENGINE_VSYNC="0")
    # The game's optional control pipe keeps the live window hidden. Contact initialization and queues stay active.
    with Listener(address="\\\\.\\pipe\\" + name, family="AF_PIPE", authkey=None) as server:
        with (request.parent / "engine.log").open("w") as log:
            game = subprocess.Popen([str(exe)], cwd=exe.parent, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                connected = queue.Queue()
                def accept():
                    try:
                        connected.put(server.accept())
                    except OSError as exc:
                        connected.put(exc)
                threading.Thread(target=accept, daemon=True).start()
                connect_until = time.monotonic() + 30
                while True:
                    try:
                        pipe = connected.get(timeout=.1)
                        break
                    except queue.Empty:
                        if game.poll() is not None or time.monotonic() >= connect_until:
                            raise RuntimeError(f"Engine did not connect to the live pipe (exit {game.poll()}).")
                if isinstance(pipe, OSError):
                    raise pipe
                with pipe:
                    until = time.monotonic() + 480
                    while game.poll() is None and time.monotonic() < until:
                        if pipe.poll(.2):
                            try:
                                pipe.recv_bytes()
                            except EOFError:
                                break
                            pipe.send_bytes(struct.pack("<10d", *([0.] * 9), 1.))
                            raise RuntimeError("The executable entered its drawing loop without exporting contacts.")
                code = game.wait(timeout=max(1, until - time.monotonic()))
                if code:
                    raise RuntimeError(f"Native contact readback failed with exit {code}. See engine.log.")
            finally:
                if game.poll() is None:
                    game.kill()
                    game.wait()


def results(request, extension):
    with Path(str(request) + extension).open(encoding="ascii", newline="") as file:
        return [{key: value if key == "site" else float(value) for key, value in row.items()}
                for row in csv.DictReader(file)]


def inspect(request):
    walk = results(request, ".walk.csv")
    flight = results(request, ".flight.csv")
    expected = sum(len(values[2]) for values in SITES.values())
    if len(walk) != 81 * expected or len(flight) < expected:
        raise ValueError("Incomplete native column readback")
    summary = {}
    for area in SITES:
        w = [r for r in walk if r["site"].startswith(area + "_")]
        f = [r for r in flight if r["site"].startswith(area + "_")]
        roofs = [r for r in w if r["air"] and r["head_ceiling"] < 1e18]
        target = [r for r in f if not r["winding"] and not r["overlap"] and r["raw_ceiling"] < 1e18]
        swept = [r for r in target if abs(r["initial"] - r["anchor"]) < .04 and
                 abs(r["up_accepted"] - r["raw_ceiling"]) < .22 and abs(r["down_accepted"] - r["raw_floor"]) < .22
                 and r["up_accepted"] <= r["raw_ceiling"] + .035 and r["down_accepted"] >= r["raw_floor"] - .035
                 and r["up_target"] - r["up_accepted"] > .08 and r["down_accepted"] - r["down_target"] > .08]
        heads = [r for r in roofs if r["head_below_fits"] and not r["head_above_fits"]
                 and abs(r["jump_peak_head"] - r["head_ceiling"]) < .04]
        nearest = lambda r: r["x"] ** 2 + r["y"] ** 2
        air_examples = {}
        for kind, options in (
                ("standing", [r for r in roofs if r["standing"]]),
                ("crouch_only", [r for r in roofs if r["crouching"] and not r["standing"]]),
                ("too_low", [r for r in roofs if not r["crouching"]]),
                ("head_limit", heads)):
            if options:
                air_examples[kind] = min(options, key=nearest)
        summary[area] = {"walk_columns": len(w), "finite_roofs": len(roofs), "walk_examples": air_examples,
                         "sweeps_matching_both_bounds": len(swept), "sweep": swept[0] if swept else None}
        if area == "flat":
            s = f[0]
            floor = next(r["foot_floor"] for r in w if r["x"] == 0 and r["y"] == 0)
            summary[area]["passed"] = (not any(r["folded"] or not r["standing"] for r in w)
                    and abs(s["raw_floor"] - .25 - floor) < .08 and abs(s["down_accepted"]-s["raw_floor"]) < .08
                    and abs(s["up_target"] - s["up_accepted"]) < .05 and s["down_accepted"]-s["down_target"] > .15)
            summary[area]["sweep"] = s
        else:
            summary[area]["passed"] = bool(swept and roofs and (area == "inland" or heads))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--run", action="store_true", help="Occupy the GPU for one live engine session")
    parser.add_argument("--inspect", action="store_true", help="Inspect the saved GPU results")
    args = parser.parse_args()
    out, exe = args.out.resolve(), args.exe.resolve()
    out.mkdir(parents=True, exist_ok=True)
    request = out / "columns.txt"
    lines = [f"{site}_{i} {lat:.9f} {lon:.9f} {z:.4f}" for site, (lat, lon, zs) in SITES.items()
             for i, z in enumerate(zs)]
    request.write_text("\n".join(lines) + "\n", encoding="ascii")
    if args.run:
        if Path(str(request) + ".walk.csv").exists():
            raise FileExistsError("Select a fresh output directory for another GPU run.")
        land(exe, request)
    if args.run or args.inspect:
        report = inspect(request)
        shaders = [exe.parent/name for name in ("WalkGroundSource.cso", "WalkGround.cso", "FlightTerrain.cso", "FlightGround.cso")]
        hashes = {p.name: digest(p) for p in [exe, request, *shaders]}
        (out/"report.json").write_text(json.dumps({"sha256": hashes, "sites": report}, indent=2)+"\n")
        print(json.dumps({key: {k: v for k, v in value.items() if k not in ("sweep", "walk_examples")}
                          for key, value in report.items()}, indent=2))
        if not all(site["passed"] for site in report.values()):
            raise SystemExit("One or more native field checks remain unresolved. See the CSV and report.json.")
