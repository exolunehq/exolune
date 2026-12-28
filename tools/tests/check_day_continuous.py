"""Continuous, metered LiveKit acceptance run. Uses a fresh native game and a temporary profile.

Keep the test window in front while the walker uses arrows, Shift and the mouse.
Only the initial house row loads. No console command moves the player or ship.
The checkpoints below assert observed state, never change the simulation.
"""

import argparse
import ctypes
import json
import os
import tempfile
import time
from ctypes import wintypes
from math import atan2, cos, degrees, hypot, pi, radians, sin
from pathlib import Path
from unittest.mock import patch

from check_day_livekit import (
    PARCOURS,
    ROOT,
    Flight,
    Logbook,
    entries,
    sample,
    since,
    stage_game,
    turn,
    until,
    user32,
)
from check_flight_computer_replay import capture_mouse


def state():
    return sample(book)


def title():
    buf = ctypes.create_unicode_buffer(4096)
    user32.GetWindowTextW(wintypes.HWND(game.hwnd), buf, len(buf))
    return " ".join(
        x for x in buf.value.split("|") if "position " in x or "La relève" in x
    )


def voice(phrase):
    start = since(book)
    _, orders, _ = turn(game, book, phrase, voice=True)
    print(
        entries(book, "test_tool", start),
        [(o["command"], o.get("arguments")) for o in orders],
        title(),
        flush=True,
    )
    return orders


# Surveyed fixture coordinates of this specific review home, in east/north metres.
LAT, LON = -11.003007608087, 63.677973632801
DEG = 6378000 * pi / 180


def xy(s=None):
    s = s or state()
    return ((s["lon"] - LON) * DEG * cos(radians(LAT)), (s["lat"] - LAT) * DEG)


def pos():
    s = state()
    x, y = xy(s)
    print(
        f"{x:.3f} {y:.3f} z {s['altitude_m']:.3f} cap {s['heading_deg']:.2f} {s['view']} {s.get('mode')} age {time.monotonic() - s.get('sampled_at', 0):.2f}"
    )


def check_focus():
    if user32.GetForegroundWindow() != game.hwnd:
        raise RuntimeError("Test game lost focus")


def new(s=None):
    t = (s or state()).get("sampled_at", 0)
    begin = time.monotonic()
    while time.monotonic() - begin < 2:
        n = state()
        if n.get("sampled_at", 0) > t:
            return n
        time.sleep(0.007)
    raise RuntimeError("missing telemetry")


def rotate_to(target):
    for _ in range(5):
        s = state()
        d = (target - s["heading_deg"] + 180) % 360 - 180
        if abs(d) < 0.18:
            return
        check_focus()
        user32.mouse_event(1, round(radians(d) / 0.002), 0, 0, 0)
        time.sleep(0.10)
        new()
    if abs((target - state()["heading_deg"] + 180) % 360 - 180) > 1:
        raise RuntimeError("mouse capture")


def press(vk, down):
    if down:
        check_focus()
    scan = user32.MapVirtualKeyW(vk, 0)
    user32.keybd_event(
        vk, scan, (1 if vk in (37, 38, 39, 40) else 0) | (0 if down else 2), 0
    )


def hold(dt, vk=38):
    check_focus()
    try:
        press(vk, True)
        time.sleep(dt)
    finally:
        press(vk, False)
    time.sleep(0.4)


def walk(x, y, tol=0.08, run=False, tries=3):
    for _ in range(tries):
        start = xy()
        dx, dy = x - start[0], y - start[1]
        dist = hypot(dx, dy)
        if dist < tol:
            return True
        rotate_to(degrees(atan2(dx, dy)))
        if dist < 0.32:
            hold(max(0.033, dist / 1.5))
        else:
            check_focus()
            try:
                sprint = run and dist > 3
                if sprint:
                    press(16, True)
                press(38, True)
                t = last = time.monotonic()
                best = dist
                s = state()
                while time.monotonic() - t < max(2, dist * 1.35):
                    check_focus()
                    s = new(s)
                    if s["view"] != "walk":
                        break
                    ex, ny = xy(s)
                    left = hypot(x - ex, y - ny)
                    if left < (0.5 if sprint else 0.192):
                        break
                    if left < best - 0.03:
                        best, last = left, time.monotonic()
                    if time.monotonic() - last > 0.55:
                        break
                    d = (
                        degrees(atan2(x - ex, y - ny)) - s["heading_deg"] + 180
                    ) % 360 - 180
                    if abs(d) > 65:
                        break
                    if abs(d) > 0.5 and left > 0.3:
                        check_focus()
                        user32.mouse_event(1, round(radians(d) * 360), 0, 0, 0)
            finally:
                press(38, False)
                if sprint:
                    press(16, False)
            time.sleep(0.39)
        a, b = xy()
        if hypot(x - a, y - b) < tol:
            return True
        if hypot(a - start[0], b - start[1]) < 0.025:
            break
    print("stopped before", x, y, end=" ")
    pos()
    return False


def path(points, tol=0.09, run=False):
    for point in points:
        if not walk(*point, tol=tol, run=run):
            return False
        pos()
    return True


room = [(0.93, 0.60), (2.09, 1.05), (2.78, 1.22), (2.88, 1.07)]
stairs = [
    (3.374 + 0.68 * cos(radians(a)), 1.536 + 0.68 * sin(radians(a)))
    for a in range(-123, 163, 15)
]
ground = [
    (2.36, 1.73),
    (1.93, 1.54),
    (1.36, 1.54),
    (1.18, 1.63),
    (0.71, 2.11),
    (0.54, 2.37),
    (-0.15, 3.19),
    (-0.35, 3.57),
    (-0.66, 3.74),
    (-1.70, 3.34),
    (-1.98, 2.22),
    (-2.25, 0.30),
    (-3.14, -0.90),
]
porch = [(-3.80, -1.26), (-4.45, -1.51), (-5.05, -1.74), (-5.39, -1.87), (-5.42, -2.36)]
avenue = [
    (-7.92, -3.31),
    (-16.86, -30.60),
    (-5.25, -34.38),
    (6.80, -38.18),
    (18.88, -41.86),
    (31, -45.44),
    (43.14, -48.91),
    (55.31, -52.27),
    (67.52, -55.52),
    (73.63, -57.10),
    (85.88, -60.19),
    (98.17, -63.16),
    (103.82, -59.17),
    (109.47, -53.51),
    (114.42, -48.56),
]


def ramp_approach():
    # This fixture parks the V9 at 45 degrees. Aim just behind the last tread.
    ax, ay = xy(state()["remote_ship"])
    offset = 6.75 / 2**0.5
    return ax - offset, ay - offset


def st():
    s = state()
    print(
        title(),
        {
            k: round(s[k], 2) if isinstance(s[k], float) else s[k]
            for k in (
                "body",
                "phase",
                "autopilot",
                "outcome",
                "speed_mps",
                "distance_m",
                "pitch_deg",
                "look_yaw_deg",
                "look_pitch_deg",
                "clearance_m",
                "mission",
                "hatch",
            )
            if k in s
        },
    )


def watch():
    until(lambda: "[passage]" in title(), 200, "other shuttle")
    capture_mouse(game)
    until(lambda: state()["view"] == "cockpit", 8, "pilot seat")
    # Turn only the head while the pilot flies. Watch the actual salute.
    for _ in range(20):
        s = state()
        assert s["body"] == -1 and s["autopilot"] == "route"
        dy = round(radians(s["look_pitch_deg"] - 5) / .003)
        dx = round(radians(-53 - s["look_yaw_deg"]) / .003)
        check_focus()
        if abs(dx) + abs(dy) > 4:
            user32.mouse_event(1, dx, dy, 0, 0)
        time.sleep(1)
        if "[salut]" in title():
            break
    st()


def cockpit():
    for _ in range(2):
        s = state()
        if s["view"] == "cockpit":
            return
        game.key(9)
        until(lambda previous=s["view"]: state()["view"] != previous, 8, "view change")
    st()


def land():
    until(lambda: "[arrivee]" in title(), 300, "mission touchdown")
    until(lambda: state().get("phase") == "parked", 12, "stationary ship")
    st()
    assert state()["body"] == 0 and state()["gear"] == 1 and state()["hatch"] == 0
    game.key(ord("5"))
    until(
        lambda: "[fin]" in title(),
        28,
        "ramp deployed and delivery acknowledged",
    )
    until(lambda: state().get("hatch") == 1, 5, "physical ramp")
    st()
    print("DELIVERED", flush=True)


def play():
    global book
    if not __debug__:
        raise RuntimeError("Run acceptance checks without -O")
    game.agents()
    book = Logbook(game.path)
    until(lambda: state().get("mode") == "walk", 45, "home")
    assert "[matin]" in title()
    answers = voice("Bonjour, quel est le programme de la journée ?")
    assert not answers
    decisions = voice("J'accepte la mission.")
    assert [item["command"] for item in decisions] == ["decision"]
    until(lambda: "[quai]" in title(), 12, "accepted offer")
    assert state()["mode"] == "walk"
    game.key(0x1B)
    time.sleep(0.25)
    capture_mouse(game)
    if not path(room + stairs + ground + porch, 0.08):
        raise AssertionError("home exit")
    if not path(avenue, 0.30, True):
        raise AssertionError("spaceport access")
    assert state()["remote_ship"]["ramp_open"]
    if not walk(*ramp_approach(), tol=0.07):
        raise AssertionError("V9 ramp")
    rotate_to(45)
    hold(4.72)
    until(lambda: state().get("mode") == "shuttle_cabin", 4, "ramp to cabin")
    game.key(ord("E"))
    time.sleep(1)
    hold(2.69)
    game.key(ord("E"))
    until(
        lambda: (
            state().get("at_helm")
            and state().get("mission_active")
            and "[embarquement]" in title()
        ),
        20,
        "crew ready",
    )
    start = since(book)
    orders = voice("Emmène-nous à destination de la mission et pose-toi.")
    assert (
        len(orders) == 1
        and orders[0]["command"] == "route"
        and orders[0]["arguments"][:3] == [1, 1, 0]
    ), orders
    until(lambda: "[montee]" in title(), 140, "takeoff")
    crew = state()["mission"]["passengers_aboard"]
    assert crew == 8, crew
    watch()
    assert "[salut]" in title()
    time.sleep(6)
    cockpit()
    land()
    verify_transfer(book, start, game.path)


def verify_transfer(log, start, profile):
    flight = [
        row
        for row in entries(log, "test_sample", start)
        if row.get("phase") in ("takeoff", "flight", "approach")
    ]
    assert {row["phase"] for row in flight} == {"takeoff", "flight", "approach"}
    assert {row["body"] for row in flight} == {-1, 0}
    assert all(row["mission"]["passengers_aboard"] == 8 for row in flight)
    assert all(row["autopilot"] in ("departure", "route", "landing") for row in flight)
    assert [a["command"] for a in entries(log, "flight", start)] == ["route"]
    landed = sample(log)
    assert landed["outcome"] == "landed" and landed["speed_mps"] < 0.01
    assert landed["hatch"] == 1 and not landed.get("mission_active")
    support = landed["altitude_m"] - landed["clearance_m"]
    assert abs(support - flight[0]["mission"]["ground_m"]) < 0.1
    # Cross-check against the installed dome survey, independent of the guidance computer.
    bank = Path(os.environ.get("MYPLANETENGINE_CITY_MOON_ASSETS") or ROOT / "assets/banks/spatioport")
    survey = json.loads((bank / "domes.json").read_text(encoding="utf-8"))
    deck = next(row["deck_z"] for row in survey if row["name"] == "Pad 1")
    assert abs(support - deck) < 0.1, landed
    (saved,) = profile.glob("programme-*-releve.txt")
    assert saved.read_text(encoding="utf-8").split()[-1] == "fin"
    print(
        "PASS: live French briefing, accepted on foot, eight passengers, automated transfer, observed salute, lunar contact and ramp."
    )


def run(url):
    global game
    user32.SetProcessDPIAware()
    with (
        tempfile.TemporaryDirectory(
            dir=ROOT / "x64/Release", prefix="day-flight-"
        ) as stage,
        tempfile.TemporaryDirectory(prefix="exolune-day-") as profile,
        patch.dict(
            os.environ, {"EXOLUNE_LIVEKIT_URL": url, "EXOLUNE_TEST_FOLLOW_WALK": "1"}
        ),
    ):
        game = Flight(
            None,
            Path(profile),
            None,
            "navette",
            exe=stage_game(Path(stage)),
            parcours=PARCOURS,
            camera="cockpit",
        )
        try:
            play()
        finally:
            game.close()
            # Allow the game's job to release the audio device and temporary profile.
            time.sleep(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        required=True,
        help="LiveKit project URL. Uses paid inference and real foreground controls.",
    )
    run(parser.parse_args().url)
