"""Speak French to a deployed LiveKit agent in a fresh native La relève game.

--url uses paid inference. Add --text to test natural dialogue without speech recognition.
--offline uses typed input and a loopback model.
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


def ask(game, book, phrase, prior=None, choice=None, *, typed=False):
    start = since(book)
    if game.server:
        # The fixture acts as the model and supplies only a structured choice.
        game.server.command = ("answer_programme", dict(
            offer_id=prior["id"], revision=prior["revision"], choice=choice,
        )) if choice else ("read_programme", {})
    answer, actions, _ = turn(game, book, phrase, voice=not game.server and not typed)
    tools = entries(book, "test_tool", start)
    if game.server:
        assert game.server.results.get(timeout=5)
    elif choice:
        assert tools.count("answer_programme") == 1, tools
    else:
        assert "answer_programme" not in tools, tools
    readings = entries(book, "test_programme", start)
    assert answer.strip() and readings, (answer, tools)
    day = readings[0]
    assert day["active"] and day["id"] == "releve" and day["observer"]["mode"] == "walk", day
    if not choice:
        assert not actions, actions
        return day
    assert len(actions) == 1, (tools, actions)
    if prior:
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
        final = ask(game, book, "Oui, accepte la mission.", later, "accept")
        assert final["stage"] == "quai", final
    assert not final["choices"], final
    mode = "local SDK" if game.server else "French LiveKit voice"
    print(f"PASS: {mode}, native briefing -> plus_tard -> {final['stage']}, no vehicle command.")
    if game.server and not decline:
        # Revisit the morning in the same process, with a new revision.
        game.change_site(1)
        save = next(game.path.glob("programme-*-releve.txt"))
        until(lambda: save.read_text(encoding="utf-8").split()[-1] == "matin", 30, "new watch question")
        fresh = dict(first, revision=final["revision"] + 1)
        assert ask(game, book, "Oui, carrément.", fresh, "accept")["stage"] == "quai"


def dialogue(game):
    """Use the deployed model to infer each action. Never send the expected choice to the model."""
    game.agents()
    book = Logbook(game.path)
    until(lambda: sample(book).get("mode") == "walk", 45, "fresh day at home")
    first = ask(game, book, "Oui, carrément.", choice="accept", typed=True)
    assert first["stage"] == "quai"
    save = next(game.path.glob("programme-*-releve.txt"))
    game.change_site(1)
    until(lambda: save.read_text(encoding="utf-8").split()[-1] == "matin", 30, "new offer")
    info = ask(game, book, "J’ai pas dit que j’acceptais. Ils sont combien, déjà ?", typed=True)
    assert info["stage"] == "matin" and info["revision"] > first["revision"]
    assert save.read_text(encoding="utf-8").split()[-1] == "matin"
    accepted = ask(game, book, "Mais je t'ai dit oui, je veux bien la faire.", info, "accept", typed=True)
    assert accepted["stage"] == "quai"
    game.change_site(5)
    until(lambda: sample(book).get("phase") == "flight", 30, "passing shuttle")
    start = since(book)
    reply, actions, _ = turn(game, book, "Elle va où, cette navette sur ma gauche ?", voice=False)
    assert reply.strip() and not actions and "answer_programme" not in entries(book, "test_tool", start)
    day = entries(book, "test_programme", start)[0]
    assert day["stage"] == "passage" and not day["choices"] and day["traffic"]["bearing_deg"] < 0
    print("PASS: deployed LiveKit, direct and indirect assent, negated question, traffic, no flight orders.")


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

    stage("quai")
    game.change_site(2)
    stage("quai")
    game.change_site(3)
    stage("quai")
    def at_stairs():
        state = sample(book)
        return state.get("mode") == "walk" and state.get("remote_ship", {}).get("stair_distance_m", 999) < 3
    until(at_stairs, 15, "on foot at the stairs")
    assert game.tool("read_programme")["passengers_waiting"] == 8
    game.change_site(4)
    stage("embarquement")
    until(lambda: sample(book).get("at_helm"), 20, "V9 seat")
    game.tool("fly_to_place", destination="@mission", land_at_end=True)
    until(lambda: sample(book).get("autopilot") == "departure", 15, "automatic boarding")
    stage("montee", 120)
    game.change_site(5)
    stage("passage")
    day = game.tool("read_programme")
    assert not day["choices"] and day["passengers_aboard"] == 8
    assert day["traffic"]["vehicle"] == "V9" and day["traffic"]["bearing_deg"] < 0
    assert day["traffic"]["distance_m"] < 55 and not day["traffic"]["separating"]
    revision = day["revision"]
    # Leave the console open and ignore the pass. No invented acknowledgement.
    stage("traversee", 70)
    day = game.tool("read_programme")
    assert day["revision"] == revision + 1 and day["passengers_aboard"] == 8
    game.change_site(6)
    stage("traversee")
    game.tool("fly_to_place", destination="@mission", land_at_end=True)
    stage("arrivee", 120)
    game.key(0x2D)
    game.key(ord("5"))
    stage("fin")
    game.key(0x2D)
    game.change_site(2)
    stage("quai")
    print("PASS: native replay, crew departure, optional look, landing, ramp and preserved checkpoint.")


def boarding(game):
    """Exercise speech, live tool discovery and one physical checklist item with the deployed agent."""
    game.agents()
    book = Logbook(game.path)
    until(lambda: sample(book).get("mode") == "walk", 45, "morning")
    day = ask(game, book, "Oui, carrément.", choice="accept")
    assert day["stage"] == "quai" and "tools/list" in entries(book, "test_tool", 0)
    game.change_site(4)
    until(lambda: sample(book).get("mission", {}).get("checklist_action") == "passengers", 30, "crew ready")
    start = since(book)
    _, actions, _ = turn(game, book, "Fais monter les passagers, mais on reste à quai.", voice=False)
    assert entries(book, "test_tool", start).count("start_departure_step") == 1
    assert len(actions) == 1 and actions[0]["command"] == "checklist", actions
    assert actions[0]["readback"] == {"started": "passengers"}
    until(lambda: sample(book)["mission"]["passengers_aboard"] == 8, 100, "eight passengers aboard")
    state = sample(book)
    assert state["mission"]["passengers_total"] == 8
    assert state["phase"] == "parked" and state["autopilot"] == "manual"
    print("PASS: spoken acceptance, live tool discovery, eight passengers on board without launching.")


def delegated_flight(game):
    """Replay the cockpit handover, get up and leave the departure to the ship."""
    game.agents()
    book = Logbook(game.path)
    until(lambda: sample(book).get("mode") == "walk", 45, "morning")
    if not game.server:
        day = ask(game, book, "Oui, carrément.", choice="accept", typed=True)
        assert day["stage"] == "quai"
    game.change_site(4)
    until(lambda: sample(book).get("mission", {}).get("checklist_action") == "passengers", 40, "crew ready")
    target = sample(book)["mission"]
    assert target["passengers_total"] == 8

    def stand():
        game.key(0x2D)
        game.key(ord("E"))
        until(lambda: sample(book).get("view") == "walk", 15, "leave pilot seat")
        time.sleep(3)
        game.key(0x2D)

    if game.server:
        # Test the other order too. The player can already be standing when granting control.
        stand()
        state = game.reach(lambda s: s.get("can_delegate_route"), 15)
        assert not state["at_helm"] and state["phase"] == "parked"
        assert state["mode"] == state["observer"]["mode"] == "shuttle_cabin"
    start = since(book)
    if game.server:
        game.tool("fly_mission", land_at_end=False)
        repeated = game.tool("manoeuvre", action="takeoff")
        assert repeated["autopilot"] == "departure" and repeated["legs"] == 1
        assert repeated["target_body"] == target["body"]
    else:
        turn(game, book, "Et je te confie également le vol.", voice=True)
        tools = entries(book, "test_tool", start)
        print("Mission tools", tools, flush=True)
        assert tools.count("fly_mission") == 1, tools
    actions = entries(book, "flight", start)
    expected = ["route", "takeoff"] if game.server else ["route"]
    assert [a["command"] for a in actions] == expected, actions
    order = actions[0]["readback"]
    assert order["autopilot"] == "departure" and order["legs"] == 1 and not order["land_at_end"]
    assert all(abs(order["target_" + k] - target[k]) < 1e-8 for k in ("body", "lat", "lon"))
    if not game.server:
        stand()
    print("PASS: one route to the live pad, player in cabin.", flush=True)
    last = None

    def airborne():
        nonlocal last
        state = sample(book)
        step = state.get("mission", {}).get("checklist_action")
        status = (state.get("phase"), state.get("autopilot"), step)
        if status != last:
            print("Departure", status, flush=True)
            last = status
        assert state["view"] == "walk" and not state["at_helm"]
        assert state.get("autopilot") in ("departure", "route"), state
        return state if state["autopilot"] == "route" and step == "complete" else None

    state = until(airborne, 165, "autonomous transfer")
    assert state["mission"]["passengers_aboard"] == 8 and state["hatch"] == 0
    assert state["target_body"] == target["body"] and state["phase"] == "flight"
    print("PASS: eight aboard, airborne on route from the cabin without prompting.", flush=True)
    if not game.server:
        for phrase in ("Tu fais quoi là ?", "Tu es là ordinateur, tu me réponds ?"):
            first = since(book)
            reply, orders, _ = turn(game, book, phrase, voice=False)
            print("Status tools", entries(book, "test_tool", first), flush=True)
            assert reply.strip() and not orders, (reply, [o["command"] for o in orders])
        assert not entries(book, "dialogue_error", start)
    assert [a["command"] for a in entries(book, "flight", start)] == expected
    game.key(0x2E)
    until(lambda: sample(book).get("autopilot") == "hold", 8, "cancel to hover in the cabin")
    print("PASS: manual cancellation from the cabin.")


def controls(game):
    """Test raw text, a suggested reply, independent rovers and a temporary ship command."""
    game.agents()
    book = Logbook(game.path)
    until(lambda: sample(book).get("mode") == "walk", 45, "morning")
    day = ask(game, book, "1 ou 2 personnes de plus seraient possibles ?")
    assert day["stage"] == "matin"
    # Click the first suggestion. A read-only model must leave the offer untouched.
    rect = wintypes.RECT()
    user32.GetClientRect(wintypes.HWND(game.hwnd), ctypes.byref(rect))
    scale = min((rect.right - 24) / 810, (rect.bottom - 24) / 608, max(1, rect.bottom / 830), 1.8)
    x, y = round(rect.right / 2 - 255 * scale), round(rect.bottom / 2 - 136 * scale)
    start = since(book)
    game.server.command = "read_programme", {}
    user32.PostMessageW(game.hwnd, 0x202, 0, x | (y << 16))
    until(lambda: entries(book, "answer", start), 20, "suggested reply via agent")
    assert game.server.results.get(timeout=5)
    assert entries(book, "pilot", start) == ["J’accepte"] and not entries(book, "flight", start)
    assert game.tool("read_programme")["stage"] == "matin"
    print("PASS: leading digits stay in the message, a click alone cannot decide.")
    game.change_site(3)
    until(lambda: sample(book).get("at_helm"), 20, "V9 at the quay")
    day = game.tool("read_programme")
    game.tool("answer_programme", offer_id=day["id"], revision=day["revision"], choice="accept")
    state = game.reach(lambda state: state.get("mission", {}).get("checklist_action") == "passengers", 20)
    assert state["autopilot"] == "manual"
    assert "error" in game.tool("start_departure_step", action="engines")
    assert game.tool("start_departure_step", action="passengers") == {"started": "passengers"}
    assert "error" in game.tool("start_departure_step", action="passengers")
    assert game.state()["mission"]["checklist_running"]
    print("PASS: boarding order, duplicate and out-of-order checklist items.")
    game.change_site(7)
    until(lambda: sample(book).get("nearby_rover"), 30, "lunar rovers")

    def rovers():
        return {r["rover_id"]: r for r in game.tool("list_vehicles")["rovers"]}

    fleet = rovers()
    ids = [i for i, r in fleet.items() if r["distance_m"] > 12][:2]
    assert len(ids) == 2, fleet
    print("Rovers", [(i, fleet[i]["name"], round(fleet[i]["distance_m"])) for i in ids])
    for i in ids:
        result = game.tool("drive_rover", rover_id=i, throttle=.4, steering=0, seconds=4)
        assert any(r["rover_id"] == i and r["guidance"] == "direct" for r in result["rovers"]), result
    moving = rovers()
    assert all(moving[i]["guidance"] == "direct" for i in ids), moving
    assert all(abs(moving[i]["speed_mps"]) > 0 for i in ids), moving
    game.tool("guide_rover", action="stop", rover_id=ids[0])
    assert rovers()[ids[1]]["guidance"] == "direct"
    until(lambda: all(r["guidance"] == "idle" for r in rovers().values()), 20, "automatic braking")
    for i in ids:
        game.tool("guide_rover", action="home", rover_id=i)
    game.key(0x2E)
    assert all(r["guidance"] == "idle" for r in rovers().values())
    print("PASS: two remote rovers, per-vehicle stop, expiry, home and manual override.")
    game.change_site(8)
    until(lambda: sample(book).get("at_helm"), 20, "in flight")
    state = game.tool("pilot_ship", forward_mps=0, right_mps=0, up_mps=5, seconds=3)
    assert state["autopilot"] == "direct", state
    held = game.reach(lambda s: s["autopilot"] == "hold" and s["speed_mps"] < .5, 25)
    climb = held["altitude_m"] - state["altitude_m"]
    assert climb > 1, (state["altitude_m"], held["altitude_m"])
    print(f"Observed climb {climb:.1f} m, hover speed {held['speed_mps']:.2f} m/s")
    game.tool("pilot_ship", forward_mps=2, right_mps=0, up_mps=0, seconds=5)
    game.key(0x2E)
    assert game.state()["autopilot"] == "manual"
    print("PASS: direct velocity, automatic hover and manual takeover.")


def run(args):
    user32.SetProcessDPIAware()
    with (
        tempfile.TemporaryDirectory(dir=ROOT / "x64/Release", prefix="day-replay-") as stage,
        tempfile.TemporaryDirectory(prefix="exolune-day-") as profile,
        local_model() if args.offline else nullcontext() as server,
        patch.dict(os.environ, {"EXOLUNE_TEST_FOLLOW_WALK": "1" if args.boarding or args.flight else "0",
                                **({} if args.offline else {"EXOLUNE_LIVEKIT_URL": args.url})}),
    ):
        game = Flight(server, Path(profile), args.scans, "navette", exe=stage_game(Path(stage)),
                      parcours="tools/tests/2026-12-28.txt" if args.controls else PARCOURS, camera="libre")
        try:
            if args.flight:
                delegated_flight(game)
            elif args.boarding:
                boarding(game)
            elif args.controls:
                controls(game)
            elif args.text:
                dialogue(game)
            else:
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
    parser.add_argument("--boarding", action="store_true", help="LiveKit voice plus a single departure order")
    parser.add_argument("--flight", action="store_true", help="Delegate the mission and travel standing in the cabin")
    parser.add_argument("--controls", action="store_true", help="Check direct vehicle control and suggested replies offline")
    parser.add_argument("--text", action="store_true", help="Replay natural French text against LiveKit")
    parser.add_argument("--decline", action="store_true", help="Decline instead of accepting after deferral")
    parser.add_argument("--review", action="store_true", help="Also test native flight and review shortcuts offline")
    options = parser.parse_args()
    if options.flight and (options.boarding or options.controls or options.text or options.decline or options.review):
        parser.error("--flight requires --url or --offline alone")
    if options.boarding and (options.offline or options.text or options.decline):
        parser.error("--boarding requires --url alone")
    if options.controls and (not options.offline or options.review or options.decline):
        parser.error("--controls requires --offline only")
    if options.text and (options.offline or options.decline):
        parser.error("--text requires --url without --decline")
    if options.review and (options.decline or not options.offline):
        parser.error("--review requires --offline without --decline")
    run(options)
