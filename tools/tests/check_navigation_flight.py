"""Native navigation regressions. Use the local companion fixture and a disposable logbook."""
import argparse
import queue
import tempfile
import threading
import time
from pathlib import Path

from check_flight_computer import Fixture, Flight, ThreadingHTTPServer
from check_v9_cabin import cabin
from check_v9_recall import RecallTrace, same_position

PARCOURS = "tools/tests/2026-12-20-navigation.txt"
RECALL = "tools/tests/2026-12-20-rappel-v9.txt"
FIELDS = (
    "error body view phase autopilot outcome clearance_m speed_mps horizontal_mps pad_gap_m slope_deg "
    "landing_status target_clearance_m speed_override speed_limit_reason guidance_clearance_m "
    "target_speed_mps speed_limit_mps leg legs land_at_end status distance_m ramp_distance_m ramp_open "
    "target_body off_pad recall gear hatch"
).split()


def report(title, state):
    values = {k: round(v, 3) if isinstance(v, float) else v for k, v in state.items() if k in FIELDS}
    print(title, values, flush=True)
    return state


def site(game, index):
    if index != 1:
        game.change_site(index)
    return report(f"F{index}", game.state())


def hold(game):
    state = report("Hold", game.tool("manoeuvre", action="hold"))
    assert state.get("phase") == "flight" and state.get("autopilot") == "hold", state


def slopes(game):
    for index in (1, 2):
        site(game, index)
        assert game.tool("manoeuvre", action="land")["autopilot"] == "landing"
        if index == 2:
            approach = game.reach(lambda s: s["phase"] == "approach", 15)
            report("Approach", approach)
            hold(game)
            assert game.tool("manoeuvre", action="land")["autopilot"] == "landing"
        landed = game.reach(lambda s: s["phase"] == "parked" or s["autopilot"] == "hold", 60)
        report("Landing", landed)
        assert landed["phase"] == "parked" and landed["outcome"] == "landed", landed
        assert 4 < landed["slope_deg"] <= 18 and abs(landed["pad_gap_m"]) < 0.13, landed


def route(game):
    site(game, 6)
    points = [
        dict(place=None, body=-1, latitude=lat, longitude=lon, ground_m=0.0)
        for lat, lon in [(7.689897, -117.67645), (8.027025, -117.63489)]
    ]
    assert game.tool("create_route", name="Contour", waypoints=points)["waypoints"] == 2
    start = game.tool("follow_route", name="Contour", land_at_end=False)
    assert start["autopilot"] == "route" and start["legs"] == 2, start

    def change(**args):
        s = report("Adjust", game.tool("adjust_guidance", **args))
        assert s["autopilot"] == "route" and s["leg"] == 1 and s["legs"] == 2, s
        assert s["target_lat"] == start["target_lat"] and s["target_lon"] == start["target_lon"], s
        assert s["target_clearance_m"] == 2000, s
        return s

    change(clearance_m=2000)
    normal = change(speed_mps=800)
    assert normal["speed_limit_reason"] == "comfort" and normal["speed_limit_mps"] < 800, normal
    fast = change(speed_override=True, lift_limit_quote="lève la limite")
    assert fast["speed_override"] and fast["speed_limit_mps"] >= 800 and fast["target_speed_mps"] == 800, fast
    report("Cruise", game.reach(lambda s: s["horizontal_mps"] > 700, 25))
    reset = change(speed_override=False, land_at_end=True)
    assert reset["land_at_end"] and not reset["speed_override"], reset
    assert reset["speed_limit_mps"] == normal["speed_limit_mps"], reset
    hold(game)


def low_pass(game):
    site(game, 3)
    course = game.tool("set_course", heading_deg=147, speed_mps=200, clearance_m=60)
    assert course["target_clearance_m"] == 60 and course["guidance_clearance_m"] >= 150, course
    safe = game.reach(lambda s: s["horizontal_mps"] > 190 and s["clearance_m"] > 150, 25)
    report("Protected", safe)
    fast = game.tool("adjust_guidance", speed_override=True, lift_limit_quote="lève la limite")
    assert fast["speed_override"] and fast["target_heading_deg"] == 147, fast
    low = game.reach(lambda s: abs(s["clearance_m"] - 60) < 5 and s["horizontal_mps"] > 190, 25)
    report("Low pass", low)
    assert low["target_speed_mps"] == 200 and low["autopilot"] == "heading", low
    reset = game.tool("adjust_guidance", speed_override=False)
    assert reset["guidance_clearance_m"] >= 150 and reset["speed_limit_mps"] < 120, reset
    hold(game)


def pickup(game, index, body, landing="terrain", previous=None):
    before = site(game, index)
    assert before["view"] == "walk" and before["body"] == body, before
    if previous:
        same_position(previous, before["remote_ship"])
        assert before["remote_ship"]["phase"] == "parked" and before["remote_ship"]["ramp_open"], before
    if body == 1:  # no designated pad on Moon 2, natural touchdown can still work
        refused = game.tool("summon_vehicle", vehicle="shuttle", landing="pad")
        assert "error" in refused, refused
        after = game.state()
        same_position(before, after)
        if before.get("remote_ship", {}).get("phase") == "parked":
            same_position(before["remote_ship"], after["remote_ship"])
    answer = report("Summon", game.tool("summon_vehicle", vehicle="shuttle", landing=landing))
    trace = RecallTrace(before, answer, landing)
    start = time.monotonic()
    while not trace.final and time.monotonic() - start < 80:
        at = time.monotonic()
        state = game.state()
        trace.observe((at + time.monotonic()) / 2, state)
    ship = trace.finish()["remote_ship"]
    return report("Ramp accessible", ship)


def recall(game):
    """Keep the same V9 through a local hop, a moon transfer and another local hop."""
    origin = site(game, 1)
    assert origin["at_helm"] and origin["phase"] == "parked" and origin["body"] == -1, origin
    if origin["hatch"] != 1:
        origin = game.reach(lambda state: state["hatch"] == 1, 10)
    pier = pickup(game, 2, -1, "pad", origin)
    moon = pickup(game, 3, 0, "terrain", pier)
    pickup(game, 4, 0, "terrain", moon)


def survey(game):
    import sqlite3
    from contextlib import closing

    game.change_site(4)
    start = game.state()
    request = dict(landscape="tropical_beach", backdrop="mountainside", only_unvisited=False)
    rows = game.tool("search_landscapes", **request)
    assert rows and "error" not in rows, rows
    for row in rows:
        assert row["kind"] == "tropical_beach" and "name" not in row, row
        assert row["rise_1km_m"] >= 100 and row["rise_3km_m"] >= 300 and row["rise_8km_m"] >= 500, row
        assert row["inland_height_m"] > 0 and row["offshore_depth_m"] > 0.35, row
    print("Survey", rows[0], flush=True)
    target = rows[0]
    for km in (20, 1):
        local = game.tool("search_landscapes", latitude=target["lat"], longitude=target["lon"],
                          max_distance_km=km, **request)
        print("Zoom", km, local[:1] if isinstance(local, list) else local, flush=True)
        assert local and all(r["distance_from_center_km"] <= km for r in local), local
    for kind in ("mountain", "volcano", "coast"):
        features = game.tool("search_landscapes", landscape=kind)
        assert features and "error" not in features, features
    assert game.state()["autopilot"] == start["autopilot"]
    with closing(sqlite3.connect(game.path / "navigation.sqlite3")) as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name IN ('terrain_sites','charted_courses')").fetchall()
        assert not db.execute("SELECT name FROM bookmarks").fetchall()


CASES = {
    "slopes": slopes,
    "survey": survey,
    "route": route,
    "low-pass": low_pass,
    "planet": lambda game: pickup(game, 8, -1),
    "moon1": lambda game: pickup(game, 9, 0, "auto"),
    "moon2": lambda game: pickup(game, 10, 1),
    "cabin": cabin,
}


def run_cases(options, parcours, cases):
    with (
        tempfile.TemporaryDirectory(prefix="exolune-nav-") as directory,
        ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server,
    ):
        server.results = queue.Queue()
        server.delayed = False
        server.requested, server.release = threading.Event(), threading.Event()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        game = Flight(server, Path(directory), options.scans, "navette", exe=options.exe, parcours=parcours)
        failures = []
        try:
            game.agents()
            for name, run in cases.items():
                try:
                    run(game)
                    print("PASS", name, flush=True)
                except (AssertionError, KeyError) as error:
                    failures.append(name)
                    print("FAIL", name, error, flush=True)
            assert not failures, failures
        finally:
            game.close()
            server.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scans")
    parser.add_argument("--exe")
    parser.add_argument("--only", choices=[*CASES, "recall"], nargs="+")
    options = parser.parse_args()
    selected = {name: run for name, run in CASES.items() if not options.only or name in options.only}
    if selected:
        run_cases(options, PARCOURS, selected)
    if not options.only or "recall" in options.only:
        run_cases(options, RECALL, {"recall": recall})


if __name__ == "__main__":
    main()
