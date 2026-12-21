"""Speak French to a deployed LiveKit agent in a fresh native La relève game.

--url uses paid inference. --offline uses typed input and a loopback model.
Run on Windows with the cockpit runtime and a Release build. The voice test
needs a French SAPI voice and the configured project URL. Both tests use
the real local tools, bridge and story.
"""

import argparse
import ctypes
import os
import queue
import tempfile
import threading
import time
from contextlib import contextmanager, nullcontext
from ctypes import wintypes
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from check_flight_computer import Fixture
from check_flight_computer_replay import (
    ROOT, Flight, Logbook, entries, sample, since, stage_game, turn, until, user32,
)

PARCOURS = "tools/tests/2026-12-21-releve.txt"


@contextmanager
def local_model():
    # Flight directs the cockpit to this endpoint and removes the cloud room URL.
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        server.results = queue.Queue()
        server.delayed = False
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
        finally:
            server.shutdown()


def ask(game, book, phrase, prior=None, choice=None):
    start = since(book)
    if game.server:
        # Send the actual player turn to the desktop SDK, including its consent check.
        game.server.command = ("answer_programme", dict(
            offer_id=prior["id"], revision=prior["revision"], choice=choice, quote=phrase,
        )) if choice else ("read_programme", {})
    answer, actions, _ = turn(game, book, phrase, voice=not game.server)
    tools = entries(book, "test_tool", start)
    if game.server:
        assert game.server.results.get(timeout=5)
    elif choice:
        assert tools.count("answer_programme") == 1, tools
    else:
        assert "read_programme" in tools and "answer_programme" not in tools, tools
    readings = entries(book, "test_programme", start)
    assert answer.strip() and readings, (answer, tools)
    day = readings[0]
    assert day["active"] and day["id"] == "releve" and day["observer"]["mode"] == "walk", day
    if not choice:
        assert not actions, actions
        return day
    assert len(actions) == 1, (tools, actions)
    assert (day["stage"], day["revision"]) == (prior["stage"], prior["revision"]), day
    action = actions[0]
    assert action["command"] == "decision" and action["arguments"] == [day["id"], day["revision"], choice], action
    result = action["readback"]
    assert result["revision"] > day["revision"] and result["id"] == day["id"], result
    assert result["observer"]["mode"] == "walk" and sample(book)["mode"] == "walk", result
    saves = list(game.path.glob("programme-*-releve.txt"))
    assert len(saves) == 1, "The native checkpoint must stay in the isolated pilot profile"
    story, version, stage = saves[0].read_text(encoding="utf-8").split()
    assert version and (story, stage) == (result["id"], result["stage"]), (story, version, stage)
    return result


def check(game, decline):
    game.agents()
    book = Logbook(game.path)
    until(lambda: sample(book).get("mode") == "walk", 45, "fresh day at home")
    first = ask(game, book, "Bonjour, quel est le programme de la journée ?")
    assert first["stage"] == "matin" and set(first["choices"]) == {"accept", "defer", "decline"}, first
    later = ask(game, book, "Plus tard.", first, "defer")
    assert later["stage"] == "plus_tard" and set(later["choices"]) == {"accept", "decline"}, later
    if decline:
        final = ask(game, book, "Je refuse la mission.", later, "decline")
        assert final["stage"] == "libre", final
    else:
        final = ask(game, book, "J'accepte la mission.", later, "accept")
        assert final["stage"] == "quai", final
    assert not final["choices"], final
    mode = "local SDK" if game.server else "French LiveKit voice"
    print(f"PASS: {mode}, native briefing -> plus_tard -> {final['stage']}, no vehicle command.")


def review(game):
    """Local only. Follow native checkpoints and flight, including an actual lunar landing."""
    book = Logbook(game.path)

    def stage(expected, timeout=30):
        def reached():
            buf = ctypes.create_unicode_buffer(4096)
            user32.GetWindowTextW(wintypes.HWND(game.hwnd), buf, len(buf))
            return f"[{expected}]" in buf.value
        try:
            until(reached, timeout, expected)
        finally:
            state = sample(book)
            print(expected, {k: state[k] for k in ("body", "phase", "autopilot", "outcome", "view", "clearance_m")
                             if k in state}, flush=True)

    def button(number):
        user32.PostMessageW(game.hwnd, 0x102, ord(str(number)), 0)

    stage("quai")
    game.change_site(2)
    stage("quai")
    game.change_site(3)
    stage("quai")
    def at_stairs():
        state = sample(book)
        return state.get("mode") == "walk" and state.get("remote_ship", {}).get("stair_distance_m", 999) < 3
    until(at_stairs, 15, "on foot at the stairs")
    game.change_site(4)
    stage("embarquement")
    until(lambda: sample(book).get("at_helm"), 20, "V9 seat")
    button(2)
    until(lambda: sample(book).get("autopilot") == "departure", 15, "automatic boarding")
    stage("montee", 120)
    game.change_site(5)
    stage("demande")
    button(1)
    stage("regard")
    stage("souvenir", 15)
    game.change_site(6)
    stage("traversee")
    button(2)
    stage("arrivee", 120)
    game.key(0x2D)
    game.key(ord("5"))
    stage("fin")
    game.key(0x2D)
    game.change_site(2)
    stage("quai")
    print("PASS: native replay, crew departure, optional look, landing, ramp and preserved checkpoint.")


def run(args):
    user32.SetProcessDPIAware()
    with (
        tempfile.TemporaryDirectory(dir=ROOT / "x64/Release", prefix="day-replay-") as stage,
        tempfile.TemporaryDirectory(prefix="exolune-day-") as profile,
        local_model() if args.offline else nullcontext() as server,
        patch.dict(os.environ, {} if args.offline else {"EXOLUNE_LIVEKIT_URL": args.url}),
    ):
        game = Flight(server, Path(profile), args.scans, "navette", exe=stage_game(Path(stage)),
                      parcours=PARCOURS, camera="libre")
        try:
            check(game, args.decline)
            if args.review:
                review(game)
        finally:
            # The game's job also owns the worker holding the temporary SQLite profile open.
            pid = game.path / "worker.pid"
            kernel = ctypes.windll.kernel32
            worker = kernel.OpenProcess(0x00100000, False, int(pid.read_text())) if pid.exists() else None
            try:
                game.close()
                if worker:
                    assert kernel.WaitForSingleObject(wintypes.HANDLE(worker), 10000) == 0
            finally:
                if worker:
                    kernel.CloseHandle(wintypes.HANDLE(worker))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--url", help="LiveKit project URL configured in the cockpit")
    mode.add_argument("--offline", action="store_true", help="Use the local SDK and loopback model")
    parser.add_argument("--scans")
    parser.add_argument("--decline", action="store_true", help="Decline instead of accepting after deferral")
    parser.add_argument("--review", action="store_true", help="Also test native flight and review shortcuts offline")
    options = parser.parse_args()
    if options.review and (options.decline or not options.offline):
        parser.error("--review requires --offline without --decline")
    run(options)
