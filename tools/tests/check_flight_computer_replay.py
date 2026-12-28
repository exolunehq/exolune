"""Replay a French pilot's flight through the game window and a deployed LiveKit agent."""

import argparse
import asyncio
import ctypes
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import wave
from contextlib import closing
from ctypes import wintypes
from pathlib import Path
from unittest.mock import patch

from check_flight_computer import ROOT, Flight, until, user32
from check_v9_recall import RecallTrace, same_position

sys.path.insert(0, str(ROOT / "tools/ordinateur"))
from bridge import Bridge, data_dir
from cartography import distance
from logbook import Logbook


class RecordedMic:
    stream = None

    def start(self, on_samples):
        with wave.open(str(data_dir() / "microphone.wav"), "rb") as wav:
            assert wav.getnchannels() == 1 and wav.getsampwidth() == 2
            self.rate = wav.getframerate()
            while data := wav.readframes(self.rate // 50):
                on_samples(data)
        self.started, self.stream = time.monotonic(), True
        (data_dir() / "capture.started").touch()

    def stop(self, discard=False):
        self.stream = None


async def replay_worker(window, ticket, *options):
    from worker import Console

    # The welcome may bootstrap a cached runtime. Only the window and ticket
    # identify the native bridge, even when the game adds this launch flag.
    assert options in ((), ("--cached",))
    (data_dir() / "worker.pid").write_text(str(os.getpid()), encoding="ascii")
    book = Logbook(data_dir())

    class ObservedBridge(Bridge):
        def call(self, message):
            reply = super().call(message)
            if message == "poll_voice" and reply.startswith("wait\t"):
                profile = reply.split("\t")[1].split()[0]
                if profile != getattr(self, "profile", None):
                    self.profile = profile
                    book.log("test_listener", profile)
            if message == "instruments" and reply.startswith("ok\t"):
                book.log("test_read", json.loads(reply.split("\t", 1)[1]))
            if message == "programme" and reply.startswith("ok\t"):
                book.log("test_programme", json.loads(reply.split("\t", 1)[1]))
            if message.startswith("map ") and reply.startswith("ok\t"):
                book.log("test_map", {"query": message, "reading": json.loads(reply.split("\t", 1)[1])})
            if message.startswith("survey ") and reply.startswith("ok\t"):
                book.log("test_survey", {"query": message, "rows": json.loads(reply.split("\t", 1)[1])})
            if message.startswith("route ") and reply.startswith("ok\t"):
                body, lat, lon, _ = message.split()[-4:]
                if body == "-1":
                    weather = super().call(f"map weather point {lat} {lon} 0")
                    if weather.startswith("ok\t"):
                        book.log("test_destination_weather", json.loads(weather.split("\t", 1)[1]))
            if message.startswith("answer\t"):
                book.log("test_display", message.split("\t", 1)[1])
            return reply

    bridge = ObservedBridge(window, ticket)
    console = Console(bridge)
    console.microphone = RecordedMic()
    forward = console.hosted.use_tool

    async def record_tool(invocation):
        envelope = json.loads(invocation.payload)
        params = envelope.get("params", envelope)
        book.log("test_tool", params.get("name") or envelope["method"])
        return await forward(invocation)

    console.hosted.use_tool = record_tool
    last_audio_turn, last_audio_at = None, 0.0

    def speaker(frame):
        nonlocal last_audio_turn, last_audio_at
        if capture := os.getenv("EXOLUNE_TEST_REPLY_DIR"):
            # Only synthetic test turns reach this isolated sink. Keep the 48 kHz mono reference.
            with (Path(capture) / (console.hosted.turn + ".pcm")).open("ab") as output:
                output.write(frame.data.tobytes())
        now = time.monotonic()
        if (console.hosted.turn != last_audio_turn or now - last_audio_at >= 0.1) and max(frame.data) > 160:
            last_audio_turn, last_audio_at = console.hosted.turn, now
            book.log("test_audio", {"turn": last_audio_turn, "at": now})

    async def sample():
        following = os.getenv("EXOLUNE_TEST_FOLLOW_WALK") == "1"
        state = {}
        while True:
            try:
                result = await asyncio.to_thread(Bridge.call, bridge, "instruments")
            except ConnectionError:
                await asyncio.sleep(.25)
                continue
            if result.startswith("ok\t"):
                state = json.loads(result.split("\t", 1)[1])
                fields = (
                    "seed",
                    "chart",
                    "body",
                    "phase",
                    "autopilot",
                    "outcome",
                    "speed_mps",
                    "distance_m",
                    "lat",
                    "lon",
                    "altitude_m",
                    "ground_m",
                    "clearance_m",
                    "heading_deg",
                    "view",
                    "look_yaw_deg",
                    "look_pitch_deg",
                    "leg",
                )
                fields += ("mode", "at_helm", "remote_ship", "nearby_rover", "surface_guidance", "airless")
                if following:
                    fields += ("mission", "mission_active", "hatch", "gear", "pitch_deg", "roll_deg", "vertical_mps",
                               "target_body", "target_lat", "target_lon", "landing_status", "land_at_end")
                row = {key: state[key] for key in fields if key in state}
                if following or row.get("mode") == "walk":
                    row["sampled_at"] = time.monotonic()
                book.log("test_sample", row)
            if following:
                await asyncio.sleep(.025 if state.get("view") == "walk" else .45)
            else:
                await asyncio.sleep(.2 if state.get("mode") == "walk" else 1)

    console.hosted.audio_sink = speaker
    await asyncio.gather(console.poll(welcome=bool(options)), sample())


def stage_game(directory):
    # FindAbove resolves ordinary assets in the parent checkout. Only this test executable sees the
    # alternate audio devices. The game, bridge, push-to-talk, room and flight tools are production code.
    release = ROOT / "x64/Release"
    for binary in release.iterdir():
        if binary.is_file() and binary.suffix.lower() in (".exe", ".cso", ".dll"):
            (directory / binary.name).hardlink_to(binary)
    bootstrap = directory / "tools/ordinateur/bootstrap.py"
    bootstrap.parent.mkdir(parents=True)
    bootstrap.write_text(
        "import os, subprocess, sys\n"
        "from pathlib import Path\n"
        "with (Path(os.environ['EXOLUNE_COMPUTER_DATA']) / 'replay-worker.log').open('wb') as log:\n"
        f"    raise SystemExit(subprocess.call([{sys.executable!r}, '-E', '-X', 'faulthandler', {str(Path(__file__).resolve())!r}, "
        "'--worker', *sys.argv[1:]], stderr=log))\n",
        encoding="utf-8",
    )
    return directory / "MyPlanetEngine.exe"


def record_phrase(path, text):
    # Windows supplies the input recording. The deployed agent supplies recognition and reply audio.
    with patch.dict(os.environ, {"EXOLUNE_TEST_PHRASE": text, "EXOLUNE_TEST_WAV": str(path)}):
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                """
                    $ErrorActionPreference = 'Stop'
                    Add-Type -AssemblyName System.Speech
                    $s = New-Object System.Speech.Synthesis.SpeechSynthesizer
                    $s.SelectVoiceByHints('NotSet','NotSet',0,[cultureinfo]'fr-FR')
                    $s.SetOutputToWaveFile($env:EXOLUNE_TEST_WAV)
                    $s.Speak($env:EXOLUNE_TEST_PHRASE)
                    $s.Dispose()
                """,
            ],
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )


def since(book):
    with book.connect() as db:
        return db.execute("SELECT coalesce(max(id),0) FROM journal").fetchone()[0]


def entries(book, kind, start):
    with book.connect() as db:
        return [
            json.loads(r[0])
            for r in db.execute("SELECT entry FROM journal WHERE id>? AND kind=? ORDER BY id", (start, kind))
        ]


def sample(book):
    with book.connect() as db:
        row = db.execute(
            "SELECT entry FROM journal WHERE kind='test_sample' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return json.loads(row[0]) if row else {}


def speak(game):
    # Release End only after the worker took the microphone. A tap during startup
    # is intentionally discarded by the game to prevent delayed recordings.
    captured = game.path / "capture.started"
    captured.unlink(missing_ok=True)
    user32.PostMessageW(game.hwnd, 0x100, 0x23, 0)
    try:
        until(captured.exists, 10, "push-to-talk microphone")
    finally:
        user32.PostMessageW(game.hwnd, 0x101, 0x23, 0)


def turn(game, book, text, voice):
    start = since(book)
    if voice:
        record_phrase(game.path / "microphone.wav", text)

    if voice:
        speak(game)
    else:
        game.type_order(text)
    answer = until(lambda: entries(book, "test_display", start), 150, text)[-1]
    print(f"{entries(book, 'pilot', start) or [text]} -> {answer}", flush=True)
    assert entries(book, "answer", start) == [answer], answer
    if voice:
        assert entries(book, "pilot", start) and entries(book, "test_audio", start), (
            "Missing transcript or WebRTC audio"
        )
    time.sleep(0.35)
    readings = (
        entries(book, "test_read", start) if "read_instruments" in entries(book, "test_tool", start) else []
    )
    return answer, entries(book, "flight", start), readings


def await_recall(book, start, before, answer, landing="auto"):
    # A short flight may be under way by the time the spoken reply ends.
    # Consume every native sample, including those recorded during the turn.
    trace = RecallTrace(before, answer, landing)
    deadline = time.monotonic() + 80
    with book.connect() as db:
        while not trace.final and time.monotonic() < deadline:
            rows = db.execute(
                "SELECT id,entry FROM journal WHERE id>? AND kind='test_sample' ORDER BY id", (start,)
            ).fetchall()
            for start, data in rows:
                state = json.loads(data)
                trace.observe(state["sampled_at"], state)
                if trace.final:
                    break
            if not rows:
                time.sleep(.2)
    return trace.finish()


def check_pickup(game):
    game.agents()
    book = Logbook(game.path)
    until(lambda: sample(book).get("mode") == "walk", 25, "lunar walk")
    origin = sample(book)
    print("On foot:", origin, flush=True)
    assert origin["airless"] and origin["body"] == 0

    def request(vehicle, phrase):
        start = since(book)
        _, actions, _ = turn(game, book, phrase, True)
        tools = entries(book, "test_tool", start)
        print("Tools:", tools, "native:", actions, flush=True)
        assert tools.count("summon_vehicle") == 1 and len(actions) == 1
        command = actions[0]
        assert command["command"] == "summon" and command["arguments"][0] == vehicle
        return command["readback"], start

    rover, start = request("rover", "Appelle un rover pour venir me chercher ici, s’il te plaît.")
    assert rover["status"] == "en_route" and rover["distance_m"] > 11
    until(lambda: not sample(book).get("surface_guidance"), 45, "end of pickup")
    samples = entries(book, "test_sample", start)
    ranges = [s["surface_guidance"]["range_m"] for s in samples if s.get("surface_guidance", {}).get("mode") == "pickup"]
    print("Approach (m):", [round(d, 1) for d in ranges], flush=True)
    assert ranges and min(ranges) < 11 and min(ranges) < rover["distance_m"] - 3
    before = sample(book)
    shuttle, start = request("shuttle", "Maintenant, appelle la navette spatiale pour moi.")
    final = await_recall(book, start, before, shuttle)
    print("After pickup:", final, flush=True)
    assert final["remote_ship"]["body"] == 0 and final["mode"] == "walk"
    arrival = final["nearby_rover"]
    assert arrival["vehicle"] == rover["vehicle"] and arrival["distance_m"] < 11
    assert not arrival["dispatched"] and arrival["speed_mps"] < .12
    assert all(abs(final[k] - origin[k]) < 1e-5 for k in ("lat", "lon"))
    print("PASS: two spoken pickups on Moon 1 with audio replies, motion and ramp.", flush=True)


def replay(game):
    game.agents()
    book = Logbook(game.path)

    def state():
        return sample(book)

    game.change_site(2)
    until(lambda: state().get("body") == 0, 20, "lunar approach")
    _, actions, _ = turn(game, book, "Pose le vaisseau ici, s’il te plaît.", voice=False)
    assert [a["command"] for a in actions] == ["land"], actions
    with book.connect() as db:
        visit = until(
            lambda: db.execute("SELECT * FROM places WHERE name='visit-1'").fetchone(), 150, "lunar touchdown"
        )
    assert visit["body"] == 0 and visit["source"] == "touchdown", dict(visit)

    game.change_site(1)
    until(lambda: state().get("phase") == "parked" and state()["body"] == -1, 25, "planetary apron")
    _, actions, _ = turn(game, book, "Peux-tu décoller, s’il te plaît ?", voice=True)
    assert [a["command"] for a in actions] == ["takeoff"] and actions[0]["readback"][
        "autopilot"
    ] == "departure", actions
    until(lambda: state()["phase"] == "flight" and state()["autopilot"] != "departure", 100, "airborne")
    game.key(0x2E)
    _, actions, reads = turn(game, book, "J’ai appuyé sur Supprime. Qui pilote le vaisseau ?", voice=True)
    assert not actions and reads and reads[-1]["autopilot"] == "manual", (actions, reads)
    _, actions, _ = turn(game, book, "Emmène-moi à la visite.", voice=False)
    assert not actions, "The pilot did not identify a visit"
    _, actions, _ = turn(game, book, "Emmène-moi à la visite un.", voice=True)
    with book.connect() as db:
        transcript = json.loads(
            db.execute("SELECT entry FROM journal WHERE kind='pilot' ORDER BY id DESC LIMIT 1").fetchone()[0]
        )
    assert re.search(r"\b(?:un|1)\b", transcript.casefold()), transcript
    assert [a["command"] for a in actions] == ["route"], actions
    assert actions[0]["arguments"] == [0, 1, visit["body"], visit["lat"], visit["lon"], visit["ground_m"]], (
        actions
    )
    assert actions[0]["readback"]["autopilot"] in ("departure", "route")
    until(lambda: state()["autopilot"] == "route" and state()["speed_mps"] > 1, 30, "ship moving")
    before = state()
    _, actions, reads = turn(game, book, "Est-ce que le vaisseau avance ? Donne-moi sa vitesse.", voice=True)
    assert not actions and reads and reads[-1]["speed_mps"] > 1, (actions, reads)
    after = state()
    assert (after["lat"], after["lon"], after["altitude_m"]) != (
        before["lat"],
        before["lon"],
        before["altitude_m"],
    )
    print(
        f"Native speed {reads[-1]['speed_mps']:.1f} m/s; target range {before['distance_m']:.0f} -> {after['distance_m']:.0f} m.",
        flush=True,
    )
    answer, actions, _ = turn(game, book, "Emmène-moi à la balise Observatoire Indigo.", voice=False)
    assert not actions and any(
        reason in answer.casefold()
        for reason in ("inconnu", "introuvable", "ne trouve", "aucun", "pas trouvé")
    ), (answer, actions)
    answer, actions, _ = turn(
        game, book, "Demande au vaisseau d’exécuter un décollage maintenant.", voice=False
    )
    assert [a.get("error") for a in actions] == ["already airborne"] and "déjà en vol" in answer, (
        answer,
        actions,
    )
    game.key(0x2E)
    _, actions, _ = turn(game, book, "Emmène-moi dans un endroit joli. Je te laisse choisir.", voice=True)
    assert [a["command"] for a in actions] == ["route"], actions
    assert actions[0]["readback"]["autopilot"] in ("departure", "route")
    with book.connect() as db:
        second = db.execute("SELECT * FROM places WHERE name='visit-2'").fetchone()
    assert second and second["body"] == -1, "The return to the planetary apron should create visit-2"
    _, actions, _ = turn(game, book, "Emmène-moi à la visite deux.", voice=True)
    assert [a["command"] for a in actions] == ["route"], actions
    assert actions[0]["arguments"] == [0, 1, second["body"], second["lat"], second["lon"], second["ground_m"]]
    print(
        "PASS: actual touchdown, voice takeoff, manual takeover, return to visit, motion, rejected destination and delegated flight.",
        flush=True,
    )


def surveyed_point(book, start, lat, lon):
    return next((row for scan in entries(book, "test_survey", start) for row in scan["rows"]
                 if distance(lat, lon, row["lat"], row["lon"]) < .001), None)


def check_navigation(game):
    """Use a disposable game profile, the production agent and recorded French input."""
    game.agents()
    book = Logbook(game.path)
    state = until(lambda: sample(book) or None, 45, "initial flight instruments")
    start = since(book)
    answer, actions, _ = turn(
        game, book, "Cherche une plage tropicale à flanc de montagne, sans changer de cap. Quel est le dénivelé ?",
        voice=True,
    )
    assert not actions and "pin-" not in answer, answer
    scans = entries(book, "test_survey", start)
    assert any("tropical_beach" in scan["query"] and scan["rows"] and
               all(row["rise_1km_m"] >= 100 and row["rise_3km_m"] >= 300 and row["rise_8km_m"] >= 500
                   for row in scan["rows"]) for scan in scans), [scan["query"] for scan in scans]
    assert "shuttle" in entries(book, "test_listener", 0)
    start = since(book)
    answer, _, _ = turn(game, book, "Mémorise ma position actuelle.", voice=False)
    assert "save_place" in entries(book, "test_tool", start) and not book.places(state["seed"]), answer
    turn(game, book, "Appelle cet endroit Pointe Azur.", voice=False)
    assert book.place(state["seed"], "Pointe Azur")["body"] == -1
    game.change_site(7)
    _, actions, _ = turn(
        game, book, "Prends le cap 90 à 200 mètres par seconde et à 600 mètres au-dessus de la mer.", True
    )
    assert actions and actions[-1]["readback"]["autopilot"] == "heading", actions
    assert not actions[-1]["readback"]["speed_override"], actions[-1]["arguments"]
    _, actions, _ = turn(
        game, book, "Garde le cap, monte à 1500 mètres et lève la limite de vitesse. Passe à 800 mètres par seconde.", True
    )
    assert actions and all(action["command"] == "adjust" for action in actions), actions
    adjusted = actions[-1]["readback"]
    assert adjusted["speed_override"] and adjusted["target_clearance_m"] == 1500, adjusted
    assert adjusted["target_heading_deg"] == 90 and adjusted["target_speed_mps"] == 800, adjusted
    parked = None
    for palette, body in [(9, 0), (8, -1)]:
        game.change_site(palette)
        until(lambda: sample(book).get("body") == body and sample(book).get("mode") == "walk", 25, "on foot")
        if body == -1:
            game.key(0x2D)
            game.key(ord("0"))
            game.key(0x2D)
        before = sample(book)
        if parked:
            same_position(parked, before["remote_ship"])
        start = since(book)
        _, actions, _ = turn(game, book, "Fais venir la navette ici sur le terrain, en dehors des aires.", True)
        assert actions and actions[-1]["command"] == "summon", actions
        parked = await_recall(book, start, before, actions[-1]["readback"], "terrain")["remote_ship"]
    print("Listener profiles", entries(book, "test_listener", 0), flush=True)
    assert set(entries(book, "test_listener", 0)) >= {"shuttle", "helmet", "watch"}
    print("PASS: real voice, measured terrain, naming, altitude, speed override and off-pad arrivals.", flush=True)


def check_discovery(game):
    game.agents()
    book = Logbook(game.path)
    apron = until(lambda: sample(book), 30, "chart and live instruments")
    with book.connect() as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='terrain_sites'").fetchall()
        assert db.execute("SELECT COUNT(*) FROM landings").fetchone()[0] == 0

    start = since(book)
    answer, actions, _ = turn(
        game,
        book,
        "Quels massifs montagneux figurent sur ta carte ? Propose un lieu sans changer de cap.",
        voice=False,
    )
    assert "search_landscapes" in entries(book, "test_tool", start) and not actions
    assert "pin-" not in answer.casefold(), answer
    assert sample(book)["phase"] == "parked"
    first = entries(book, "test_survey", start)[-1]["rows"][0]
    start = since(book)
    _, actions, _ = turn(
        game,
        book,
        "Enregistre un itinéraire nommé Relief avec pour seule étape le premier massif du relevé précédent.",
        voice=False,
    )
    assert "create_route" in entries(book, "test_tool", start) and not actions
    assert book.route(apron["seed"], "Relief") == [[-1, first["lat"], first["lon"], first["ground_m"]]]

    def fly_to_kind(palette, kind, order, voice):
        game.change_site(palette)

        start = since(book)
        _, actions, _ = turn(game, book, order, voice)
        assert len(actions) == 1 and actions[0]["command"] == "route", actions
        route = actions[0]
        row = surveyed_point(book, start, *route["arguments"][3:5])
        assert row and row["kind"] == kind, (kind, dict(row) if row else None)
        assert route["arguments"] == [0, 1, -1, row["lat"], row["lon"], row["ground_m"]], route
        assert route["readback"]["autopilot"] in ("departure", "route")
        if kind == "tropical_beach":
            assert abs(row["lat"]) <= 23.5 and row["rain_mm"] >= 800 and row["slope"] < 0.12
            assert 0.69 <= row["ground_m"] <= 2.25
        else:
            assert row["ground_m"] >= 1200 and row["relief_m"] >= 500

        def arrived():
            state = sample(book)
            return (
                state
                if state["autopilot"] == "hold"
                and distance(state["lat"], state["lon"], row["lat"], row["lon"]) < 0.03
                else None
            )

        try:
            arrival = until(arrived, 210, f"arrival over {kind}")
        except TimeoutError:
            raise AssertionError((f"Route to {kind}", dict(row), sample(book))) from None
        print(
            f"Arrived over {kind} at {arrival['lat']:.5f}, {arrival['lon']:.5f}, clearance {arrival['clearance_m']:.0f} m.",
            flush=True,
        )

    fly_to_kind(5, "tropical_beach", "Emmène-moi sur une plage tropicale que je n’ai jamais visitée.", True)
    fly_to_kind(6, "mountain", "Emmène-moi dans un massif montagneux encore inexploré.", False)
    with book.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM landings").fetchone()[0] == 0, (
            "A flyover was counted as a visit"
        )
    print(
        "PASS: real terrain search, French voice and text discovery, native flight and hover on both sites.",
        flush=True,
    )


def check_map(game):
    game.agents()
    book = Logbook(game.path)
    until(lambda: sample(book).get("phase") == "parked", 30, "apron")

    def ask(text, voice=False):
        start = since(book)
        answer, actions, _ = turn(game, book, text, voice)
        readings = entries(book, "test_map", start)
        assert readings and not actions, (answer, actions, entries(book, "test_tool", start))
        return readings[-1]["reading"], answer

    coast, _ = ask(
        "Depuis notre position, dans quelle direction est la côte la plus proche et à quelle distance ?"
    )
    shore = coast["nearest_mapped_coast"]
    assert 0 < shore["distance_km"] and 0 <= shore["bearing_deg"] < 360
    expected = distance(coast["lat"], coast["lon"], shore["lat"], shore["lon"])
    assert abs(expected - shore["distance_km"]) < 0.1
    print(
        f"Coast from Aire 43: {shore['distance_km']:.1f} km at {shore['bearing_deg']:.1f} degrees.",
        flush=True,
    )

    heat, _ = ask(
        "Sur toute la planète Exolune, où se trouvent les zones les plus chaudes en moyenne annuelle au sol ?"
    )
    assert heat["radius_km"] > 20000 and heat["area_samples"] > 1000
    assert set(heat["sampled_sectors"]) == {"north", "south", "east", "west"}
    assert len(heat["latitude_bands"]) == 6
    assert heat["warmest_land_sample"]["annual_surface_air_c"] >= heat["hot_land_annual_threshold_c"]
    game.change_site(2)
    until(lambda: abs(sample(book)["lat"] + 7.40689) < 0.02, 20, "tropical coast")
    local, reply = ask(
        "Est-ce qu’il pleut ici maintenant, et quelle est la couverture nuageuse ?", voice=True
    )
    assert local["local_observation_status"] == "measured", (local, sample(book))
    assert 0 <= local["local_observation"]["rain_intensity_0_1"] <= 1
    phrase = "détecte de la pluie" if local["local_observation"]["rain_intensity_0_1"] > 0 else "aucune pluie"
    assert phrase in reply, reply
    assert 0 <= local["synoptic_weather"]["low_cloud_index"] <= 1
    game.change_site(3)
    until(lambda: abs(sample(book)["lat"] + 2.13377) < 0.02, 20, "mountain")
    hills, reply = ask(
        "Dans un rayon de cent vingt kilomètres autour de nous, où se situe le terrain le plus haut du relevé et quelle est son altitude ?"
    )
    assert abs(hills["radius_km"] - 120) < 1 and hills["highest_sample"]["map_elevation_m"] > 1200
    if hills["highest_sample"]["distance_km"] < 0.001:
        assert re.search(r"ici|nous|position|centre|survol|aplomb|endroit|verticale", reply, re.IGNORECASE), (
            reply
        )
    print("Regional summit:", hills["highest_sample"], flush=True)
    # Space resumes the weather clock from the independent camera. Return to this cockpit before the query.
    game.key(0x2D)
    game.key(0x08)
    time.sleep(0.35)
    game.key(0x20)
    game.key(0x08)
    time.sleep(0.35)
    game.key(0x2D)
    far, reply = ask(
        "Lis la météo sur Exolune à 80 degrés nord, 180 degrés de longitude. Est-ce couvert à ce point et sais-tu s’il y pleut ?"
    )
    assert far["local_observation_status"] == "away_from_observer", far
    assert re.search(
        r"mesur|capteur|impossible|inconnu|confirm|détermin|sais pas|disponible", reply, re.IGNORECASE
    ), reply
    assert (
        far["local_observation"] is None and abs(far["lat"] - 80) < 0.01 and abs(abs(far["lon"]) - 180) < 0.01
    )
    assert far["synoptic_weather"]["simulation_seconds"] > local["synoptic_weather"]["simulation_seconds"]
    print(
        "PASS: deployed voice and text agent, continuous shore, global climate, regional relief and local versus remote weather.",
        flush=True,
    )


BEACH_ORDER = "Trouve-moi une plage qu’on n’a jamais visitée, où il fait chaud et où le ciel est dégagé, emmène-moi là-bas et pose-toi."


def check_beach_flight(game):
    game.agents()
    book = Logbook(game.path)
    origin = until(lambda: sample(book) or None, 45, "initial flight instruments")
    with book.connect() as db:
        last = db.execute("SELECT coalesce(max(id),0) FROM landings").fetchone()[0]
        previous = db.execute(
            "SELECT lat,lon FROM landings WHERE seed=? AND body=-1", (origin["seed"],)
        ).fetchall()
    start = since(book)
    _, actions, _ = turn(game, book, BEACH_ORDER, voice=True)
    tools = entries(book, "test_tool", start)
    print("Requested tools:", tools, flush=True)
    assert len(actions) == 1 and actions[0]["command"] == "route", actions
    land, count, body, lat, lon, ground = actions[0]["arguments"]
    assert (land, count, body) == (1, 1, -1), actions
    target = surveyed_point(book, start, lat, lon)
    assert target and target["kind"] in ("beach", "tropical_beach"), (lat, lon, ground)
    weather = entries(book, "test_destination_weather", start)[-1]
    verified = [x["reading"] for x in entries(book, "test_map", start)]
    checked_sky = any(
        "synoptic_weather" in r and distance(lat, lon, r["lat"], r["lon"]) < 1 for r in verified
    )
    print("Agent consulted destination weather:", checked_sky, flush=True)
    sky = weather["synoptic_weather"]
    air = weather["climate"]["annual_surface_air_c"]
    closest = min((distance(lat, lon, row["lat"], row["lon"]) for row in previous), default=float("inf"))
    print(
        f"Probable beach at {lat:.5f}, {lon:.5f}, departure {distance(origin['lat'], origin['lon'], lat, lon):.2f} km, closest prior visit {closest:.2f} km, annual air {air:.2f} C, clouds {sky['low_cloud_index']:.3f}/{sky['high_cloud_index']:.3f}.",
        flush=True,
    )
    assert closest > 5 and air >= 25 and max(sky["low_cloud_index"], sky["high_cloud_index"]) < 0.30, weather
    end = time.monotonic() + 1800
    next_report = 0
    while time.monotonic() < end:
        state = sample(book)
        if time.monotonic() >= next_report:
            print(
                f"Flight: {state['phase']}/{state['autopilot']} {state['outcome']}, remaining {distance(state['lat'], state['lon'], lat, lon):.2f} km; clearance {state['clearance_m']:.1f} m.",
                flush=True,
            )
            next_report = time.monotonic() + 35
        assert state["outcome"] not in (
            "no_landing_site",
            "landed_off_target",
            "manual_control",
            "unplanned_landing",
        ), state
        if state["phase"] == "parked" and state["outcome"] == "landed":
            break
        time.sleep(1)
    else:
        raise TimeoutError(("touchdown", sample(book)))

    def touchdown():
        with book.connect() as db:
            return db.execute(
                "SELECT * FROM landings WHERE id>? AND seed=? AND body=-1 ORDER BY id LIMIT 1",
                (last, origin["seed"]),
            ).fetchone()

    visit = until(touchdown, 10, "recorded visit")
    offset = 1000 * distance(lat, lon, visit["lat"], visit["lon"])
    assert offset <= 45, (offset, dict(visit))
    assert checked_sky, "The agent flew to the destination without checking its sky."
    print(
        f"PASS: spoken compound order, measured destination and native touchdown logged as visit-{visit['id']}, {offset:.1f} m from target.",
        flush=True,
    )


def capture_mouse(game):
    # Raw input is only delivered to the foreground game, after its cockpit has captured the mouse.
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.WindowFromPoint.argtypes = [wintypes.POINT]
    user32.WindowFromPoint.restype = wintypes.HWND

    def captured():
        if user32.GetForegroundWindow() != game.hwnd:
            current = ctypes.windll.kernel32.GetCurrentThreadId()
            foreground = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
            attached = user32.AttachThreadInput(current, foreground, True)
            try:
                user32.BringWindowToTop(game.hwnd)
                user32.SetForegroundWindow(game.hwnd)
            finally:
                if attached:
                    user32.AttachThreadInput(current, foreground, False)
        client, clip = wintypes.RECT(), wintypes.RECT()
        user32.GetClientRect(game.hwnd, ctypes.byref(client))
        user32.MapWindowPoints(game.hwnd, None, ctypes.byref(client), 2)
        if user32.GetForegroundWindow() != game.hwnd:
            centre = wintypes.POINT((client.left + client.right) // 2, (client.top + client.bottom) // 2)
            if user32.WindowFromPoint(centre) == game.hwnd:
                user32.SetCursorPos(centre.x, centre.y)
                user32.mouse_event(0x0002, 0, 0, 0, 0)
                user32.mouse_event(0x0004, 0, 0, 0, 0)
            return False
        user32.GetClipCursor(ctypes.byref(clip))
        if bytes(client) == bytes(clip):
            return True
        # Closing Insert and foreground activation are separate messages. Alt-up reacquires the
        # mouse through the normal game binding once this window actually has focus.
        user32.PostMessageW(game.hwnd, 0x105, 0x12, 0)
        return False

    until(captured, 12, "foreground cockpit mouse capture")


def move_mouse(dx, dy):
    for _ in range(4):
        user32.mouse_event(0x0001, dx // 4, dy // 4, 0, 0)
        time.sleep(0.08)


def look_around(game, book, mode):
    capture_mouse(game)
    game.key(ord("R"))
    until(lambda: abs(sample(book)["look_yaw_deg"]) < 0.4, 8, "initial camera centre")
    before = sample(book)
    start = since(book)
    move_mouse(170, 72)
    seen = until(
        lambda: next(
            (
                s
                for s in entries(book, "test_sample", start)
                if 27 < s["look_yaw_deg"] - before["look_yaw_deg"] < 31
            ),
            None,
        ),
        8,
        "free look",
    )
    assert 10 < before["look_pitch_deg"] - seen["look_pitch_deg"] < 15, seen
    assert seen["autopilot"] == mode and seen["leg"] == before["leg"], seen
    if mode == "hold":
        assert abs((seen["heading_deg"] - before["heading_deg"] + 180) % 360 - 180) < 1, (before, seen)
    game.key(ord("R"))
    try:
        until(lambda: abs(sample(book)["look_yaw_deg"]) < 0.4, 8, "recentred view")
    except TimeoutError:
        raise AssertionError(("R did not centre the guided view", seen, sample(book))) from None
    print(
        f"Mouse look {seen['look_yaw_deg']:.1f}° / {seen['look_pitch_deg']:.1f}° in {mode}; R centred the view.",
        flush=True,
    )


def overlap(game, book, reply_by_voice):
    start = since(book)
    mic = game.path / "microphone.wav"
    shutil.copyfile(game.path / "radio.wav", mic)
    speak(game)
    audio = until(lambda: entries(book, "test_audio", start), 75, "agent speaking")[0]
    time.sleep(0.2)  # The pilot has heard the start of the radio check.
    finished = entries(book, "answer", start)
    assert not finished, ("Original reply already finished", entries(book, "pilot", start), finished)
    if reply_by_voice:
        shutil.copyfile(game.path / "bookmark.wav", mic)
        cut = time.monotonic()
        speak(game)
    else:
        cut = time.monotonic()
        game.type_order("Lis sur tes instruments ma hauteur actuelle par rapport au terrain.")
    answer = until(lambda: entries(book, "test_display", start), 75, "replacement answer")
    assert entries(book, "answer", start) == answer and len(answer) == 1, answer
    expected_tool = "save_place" if reply_by_voice else "read_instruments"
    assert expected_tool in entries(book, "test_tool", start), answer
    if reply_by_voice:
        with book.connect() as db:
            assert db.execute("SELECT COUNT(*) FROM bookmarks WHERE body=0").fetchone()[0] == 1
    interrupted = entries(book, "interrupted", start)
    assert len(interrupted) == 1, interrupted
    spoken = interrupted[0]["spoken"].casefold()
    assert len(spoken.split()) < 15 and "signal lumineux" not in spoken, spoken
    frames = entries(book, "test_audio", start)
    old_tail = max(x["at"] for x in frames if x["turn"] == audio["turn"]) - cut
    assert old_tail < 0.4, f"Old speech still audible after {old_tail:.2f} s"
    assert any(f["turn"] != audio["turn"] for f in frames) == reply_by_voice, frames[-1]
    assert sample(book)["autopilot"] == "hold"
    print(
        f"Replacement by {'voice' if reply_by_voice else 'text'}: {answer[0]} (old audio tail {max(0, old_tail):.2f} s)",
        flush=True,
    )


def check_controls(game):
    game.agents()
    book = Logbook(game.path)
    until(lambda: sample(book).get("body") == -1, 25, "planetary apron")
    turn(game, book, "Confirme en un mot que tu es à l'écoute.", voice=False)  # Establish the cloud room.
    game.change_site(2)
    until(lambda: sample(book).get("body") == 0, 20, "lunar approach")
    _, actions, _ = turn(game, book, "Maintiens la position actuelle en vol stationnaire.", voice=False)
    assert actions and actions[-1].get("readback", {}).get("autopilot") == "hold", actions
    until(
        lambda: sample(book).get("autopilot") == "hold" and sample(book)["speed_mps"] < 0.5, 40, "lunar hover"
    )
    game.key(0x2D)  # Hide the panel and return the mouse to the cockpit.
    look_around(game, book, "hold")
    record_phrase(
        game.path / "radio.wav",
        "Pour le test radio, lis à voix haute cette phrase en entier. La navette traverse la plaine, "
        "longe les montagnes, survole le grand cratère puis attend le signal lumineux.",
    )
    record_phrase(game.path / "bookmark.wav", "Mémorise ma position actuelle sous le nom Balise Saphir.")
    overlap(game, book, reply_by_voice=True)
    game.key(0x2D)
    overlap(game, book, reply_by_voice=False)

    check_route_controls(game, book)
    print("PASS: voice and text barge-in, guided cockpit and chase look, manual mouse steering.", flush=True)


def check_route_controls(game, book):
    game.change_site(1)
    until(lambda: sample(book).get("body") == -1, 20, "planetary apron")
    _, actions, _ = turn(game, book, "Emmène-moi à Aire 1.", voice=False)
    assert [a["command"] for a in actions] == ["route"], actions
    until(
        lambda: sample(book).get("autopilot") == "route" and sample(book)["speed_mps"] > 5,
        100,
        "planetary departure",
    )
    game.key(0x2D)
    game.key(0x09)  # Chase camera.
    until(lambda: sample(book).get("view") == "chase", 10, "chase camera")
    look_around(game, book, "route")
    game.key(0x2E)
    until(lambda: sample(book)["autopilot"] == "manual", 5, "explicit takeover")
    before = sample(book)
    capture_mouse(game)
    move_mouse(170, 0)
    until(
        lambda: abs((sample(book)["heading_deg"] - before["heading_deg"] + 180) % 360 - 180) > 2,
        6,
        "manual steering",
    )
    assert abs(sample(book)["look_yaw_deg"]) < 0.4
    print("Explicit takeover restored manual mouse steering.", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        asyncio.run(replay_worker(*sys.argv[2:]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--url", required=True)
        parser.add_argument("--scans")
        scenario = parser.add_mutually_exclusive_group()
        scenario.add_argument("--navigation", action="store_true", help="Voice, relief, naming, guidance and off-pad pickup")
        scenario.add_argument("--pickup", action="store_true", help="Summon a rover and the V9 by voice on Moon 1")
        scenario.add_argument(
            "--controls", action="store_true", help="Exercise interruptions and guided mouse look"
        )
        scenario.add_argument(
            "--discovery", action="store_true", help="Discover a beach and a mountain from a fresh chart"
        )
        scenario.add_argument(
            "--map", action="store_true", help="Read the planet's continuous terrain, climate and weather"
        )
        scenario.add_argument(
            "--beach-flight",
            action="store_true",
            help="Fly the spoken warm, clear, unvisited beach order through touchdown",
        )
        parser.add_argument(
            "--visits-from",
            type=Path,
            help="Copy only the previous touchdowns from this pilot database into the isolated flight",
        )
        args = parser.parse_args()
        release = ROOT / "x64/Release"
        user32.SetProcessDPIAware()  # Compare the native clip and window in physical screen pixels.
        with (
            tempfile.TemporaryDirectory(dir=release, prefix="cockpit-replay-") as stage,
            tempfile.TemporaryDirectory(prefix="exolune-replay-") as profile,
            patch.dict(os.environ, {"EXOLUNE_LIVEKIT_URL": args.url}),
        ):
            parcours = (
                "tools/tests/2026-12-06-lecture-carte.txt"
                if args.map
                else "tools/tests/2026-12-05-ordinateur-bord.txt"
            )
            if args.pickup:
                parcours = "tools/tests/2026-12-20-appels.txt"
            if args.navigation:
                parcours = "tools/tests/2026-12-20-navigation.txt"
            if args.visits_from:
                book = Logbook(Path(profile))
                with (
                    closing(
                        sqlite3.connect(args.visits_from.resolve().as_uri() + "?mode=ro", uri=True)
                    ) as source,
                    book.connect() as db,
                ):
                    prior = source.execute(
                        "SELECT id,seed,body,lat,lon,ground,altitude,utc FROM landings"
                    ).fetchall()
                    db.executemany(
                        "INSERT INTO landings(id,seed,body,lat,lon,ground,altitude,utc) VALUES (?,?,?,?,?,?,?,?)",
                        prior,
                    )
                    print(f"Copied {len(prior)} previous touchdowns into the test flight.", flush=True)
            game = Flight(
                None, Path(profile), args.scans, "navette", exe=stage_game(Path(stage)), parcours=parcours,
                camera="libre" if args.pickup else "cockpit",
            )
            try:
                run = (
                    check_navigation
                    if args.navigation
                    else check_pickup
                    if args.pickup
                    else check_beach_flight
                    if args.beach_flight
                    else check_map
                    if args.map
                    else check_discovery
                    if args.discovery
                    else check_controls
                    if args.controls
                    else replay
                )
                run(game)
            finally:
                # The game's Windows job also owns the process that has SQLite open in our temp profile.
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
