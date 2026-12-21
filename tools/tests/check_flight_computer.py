"""Functional Windows flight test. A scripted cloud service drives the real SDK, cockpit and native flight."""

import argparse
import ctypes
import json
import math
import os
import queue
import sqlite3
import struct
import subprocess
import tempfile
import threading
import time
import uuid
from contextlib import closing
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
user32 = ctypes.windll.user32
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


def windows():
    result = set()
    hwnd = None
    while hwnd := user32.FindWindowExW(None, hwnd, "MyD3DWindowClass", None):
        result.add(hwnd)
    return result


def until(read, timeout, label):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = read()
        if value:
            return value
        time.sleep(0.25)
    raise TimeoutError(label)


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if hasattr(self.server, "calls"):
            self.server.calls.append(self.path)
            assert self.headers["Authorization"] == "Bearer " + self.server.expected_key
        if self.path == "/v1/audio/transcriptions":
            assert self.server.audio in raw and self.server.profile.transcription.encode() in raw
            self.reply(b'{"text":"Lis mon altitude."}', "application/json")
            return
        data = json.loads(raw)
        if self.path == "/cockpit-token":
            assert data["room_config"]["agents"] == [{"agent_name": "exolune-cockpit"}]
            assert data["room_name"].startswith("exolune-") and data["participant_identity"].startswith(
                "pilot-"
            )
            self.reply(
                b'{"server_url":"wss://example.livekit.cloud","participant_token":"pilot-ticket"}',
                "application/json",
            )
            return
        if self.path == "/v1/audio/speech":
            profile = self.server.profile
            assert data["model"] == profile.speech and data["voice"] == profile.voice
            assert data["input"] == "Lecture reçue." and data["response_format"] == profile.audio_format
            if profile.audio_format == "pcm":
                assert data["provider"]["options"]["elevenlabs"]["output_format"] == "pcm_24000"
                self.reply(bytes(9600), "audio/pcm;rate=24000")
            else:
                self.reply(self.server.audio, "audio/wav")
            return
        chat = self.path == "/v1/chat/completions"
        assert chat or self.path == "/v1/responses", self.path
        if hasattr(self.server, "profile"):
            assert data["model"] == self.server.profile.model
        messages = data["messages"] if chat else data["input"]
        start = max(i for i, item in enumerate(messages) if item.get("role") == "user")
        self.server.user_turns = sum(item.get("role") == "user" for item in messages)
        self.server.prior_messages = messages[:start]
        outputs = [
            m for m in messages[start:] if m.get("type") == "function_call_output" or m.get("role") == "tool"
        ]
        uid = uuid.uuid4().hex
        if not outputs:
            tool, arguments = self.server.command
            assert tool in {t.get("function", t)["name"] for t in data["tools"]}
            if self.server.delayed:
                self.server.requested.set()
                assert self.server.release.wait(10)
            output = {
                "type": "function_call",
                "name": tool,
                "arguments": json.dumps(arguments),
                "id": "fc_" + uid,
                "call_id": "call_" + uid,
                "status": "completed",
            }
        else:
            self.server.results.put(outputs[-1]["content" if chat else "output"])
            output = {
                "type": "message",
                "role": "assistant",
                "id": "msg_" + uid,
                "status": "completed",
                "content": [{"type": "output_text", "text": "Lecture reçue.", "annotations": []}],
            }
        if chat:
            message = {"role": "assistant", "content": "Lecture reçue." if outputs else None}
            if not outputs:
                message["tool_calls"] = [
                    {
                        "id": output["call_id"],
                        "type": "function",
                        "function": {"name": output["name"], "arguments": output["arguments"]},
                    }
                ]
            body = {
                "id": "chatcmpl-" + uid,
                "object": "chat.completion",
                "created": int(time.time()),
                "model": data["model"],
                "choices": [
                    {"index": 0, "finish_reason": "stop" if outputs else "tool_calls", "message": message}
                ],
            }
        else:
            body = {
                "id": "resp_" + uid,
                "object": "response",
                "created_at": int(time.time()),
                "model": data["model"],
                "status": "completed",
                "output": [output],
                "parallel_tool_calls": False,
                "tool_choice": "auto",
                "tools": data["tools"],
            }
        self.reply(json.dumps(body).encode(), "application/json")


class Flight:
    def __init__(
        self, server, directory, scans, ship, exe=None, parcours="tools/tests/2026-12-05-ordinateur-bord.txt", camera="cockpit"
    ):
        self.server, self.path = server, directory
        first = windows()
        env = dict(os.environ, EXOLUNE_COMPUTER_DATA=str(directory))
        if server is not None:
            env.pop("EXOLUNE_LIVEKIT_URL", None)
            env.update(
                EXOLUNE_COMPUTER_API_KEY="fixture",
                EXOLUNE_COMPUTER_BASE_URL=f"http://127.0.0.1:{server.server_port}/v1",
            )
        for key in ("LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
            env.pop(key, None)
        env.pop("PSMODULEPATH", None)  # let Windows PowerShell load its own built-in modules
        args = [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            "tools/lance.ps1",
            "-Resolution",
            "fenetre",
            "-ModeleVaisseau",
            ship,
            "-Camera",
            camera,
            "-DepartTest",
            "1" if ship == "navette" else "2",
            "-Parcours",
            parcours,
        ]
        if scans:
            args.extend(["-Scans", scans])
        if exe:
            args.extend(["-Exe", str(exe)])
        subprocess.run(args, cwd=ROOT, env=env, check=True)
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = wintypes.HANDLE
        expected = Path(exe or ROOT / "x64/Release/MyPlanetEngine.exe").resolve()

        def game_window():
            for hwnd in windows() - first:
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                handle = kernel.OpenProcess(
                    0x00101000, False, pid.value
                )  # synchronize and query the image path
                if not handle:
                    continue
                path = ctypes.create_unicode_buffer(32768)
                size = wintypes.DWORD(len(path))
                if (
                    kernel.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, path, ctypes.byref(size))
                    and Path(path.value) == expected
                ):
                    return hwnd, handle
                kernel.CloseHandle(wintypes.HANDLE(handle))
            return None

        self.hwnd, self.process = until(game_window, 120, "test game window")

    def close(self):
        user32.PostMessageW(self.hwnd, 0x10, 0, 0)
        if self.process:
            handle = wintypes.HANDLE(self.process)
            try:
                # Cold vehicle and walking scenes can release several GB of resources after WM_DESTROY.
                assert ctypes.windll.kernel32.WaitForSingleObject(handle, 120000) == 0
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)

    def key(self, code):
        user32.PostMessageW(self.hwnd, 0x100, code, 0)
        user32.PostMessageW(self.hwnd, 0x101, code, 0)

    def agents(self):
        # A cold graphics driver can still be building pipelines after Windows creates the window.
        # The live title is set by the render loop once the game can handle cockpit keys.
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        until(
            lambda: user32.GetWindowTextLengthW(self.hwnd) > len("MyPlanetEngine"),
            600,
            "first rendered flight",
        )
        self.key(0x2D)

        def companion_ready():
            path = self.path / "navigation.sqlite3"
            if not path.exists():
                return False
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                return db.execute("SELECT 1 FROM sqlite_master WHERE name='journal'").fetchone()

        until(companion_ready, 180, "Python companion startup")
        # A first database connection precedes the worker's first poll.
        time.sleep(1)

    def answered(self):
        with closing(sqlite3.connect(self.path / "navigation.sqlite3")) as db:
            return db.execute("SELECT COUNT(*) FROM journal WHERE kind='answer'").fetchone()[0]

    def wait_for_visits(self, count):
        # A touchdown commits on the next game update. SQLite contention can defer that write.
        def persisted():
            with closing(sqlite3.connect(self.path / "navigation.sqlite3")) as db:
                return db.execute("SELECT COUNT(*) FROM landings").fetchone()[0] >= count

        until(persisted, 10, f"persisting {count} touchdowns")

    def type_order(self, text):
        for ch in text:
            user32.PostMessageW(self.hwnd, 0x102, ord(ch), 0)
        user32.PostMessageW(self.hwnd, 0x102, 13, 0)

    def tool(self, tool_name, **args):
        self.server.command = tool_name, args
        count = self.answered()
        quote = args.get("name", "") if tool_name == "save_place" else args.get("lift_limit_quote")
        self.type_order(f"Check {tool_name} {count} " + (quote or ""))
        if self.server.delayed:
            assert self.server.requested.wait(10)
            self.key(0x2E)
            time.sleep(0.4)
            self.server.release.set()
        result = self.server.results.get(timeout=40)
        until(lambda: self.answered() > count, 12, "SDK turn completion")
        # The worker updates its ready status after persisting the answer.
        time.sleep(0.22)
        if isinstance(result, list):
            result = result[0]["text"]
        try:
            return json.loads(result)
        except (ValueError, TypeError):
            import ast

            try:
                return ast.literal_eval(result)
            except (ValueError, SyntaxError):
                return result

    def state(self):
        return self.tool("read_instruments")

    def reach(self, predicate, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            state = self.state()
            if predicate(state):
                return state
            time.sleep(0.8)
        raise AssertionError(("flight did not converge", state))

    def change_site(self, index):
        self.key(0x2D)
        self.key(0x70 + index - 1)
        time.sleep(1)
        self.key(0x2D)


def check(game):
    game.agents()
    user32.PostMessageW(game.hwnd, 0x102, 11, 0)  # Ctrl+K
    dialog = until(
        lambda: user32.FindWindowExW(None, None, "TkTopLevel", "Exolune · Services IA"), 20, "settings"
    )
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND
    assert user32.GetWindow(dialog, 4) == game.hwnd, "settings must belong to this cockpit"
    user32.PostMessageW(dialog, 0x10, 0, 0)
    start = game.state()
    assert start["at_helm"] and start["phase"] == "parked", start
    ports = game.tool("list_spaceports")
    assert {p["body"] for p in ports} >= {-1, 0}, ports
    assert game.tool("save_place", name="Aire témoin")["created"]
    assert not game.tool("save_place", name="Aire témoin")["created"]
    assert game.server.user_turns >= 2, "SDK did not reload previous turns"
    via = {
        "place": None,
        "body": start["body"],
        "latitude": start["lat"] + 0.0008,
        "longitude": start["lon"],
        "ground_m": start["ground_m"],
    }
    home = {
        "place": "Aire témoin",
        "body": start["body"],
        "latitude": start["lat"],
        "longitude": start["lon"],
        "ground_m": start["ground_m"],
    }
    conflict = dict(home, body=0)
    assert "error" in game.tool("create_route", name="Circuit", waypoints=[via, conflict])
    assert game.tool("create_route", name="Circuit", waypoints=[via, home])["waypoints"] == 2
    assert game.tool("follow_route", name="Circuit", land_at_end=True)["autopilot"] == "departure"
    game.reach(lambda s: s["autopilot"] == "route", 180)
    print("Takeoff confirmed; flying two waypoints", flush=True)
    landed = game.reach(lambda s: s["phase"] == "parked", 240)
    assert landed["outcome"] == "landed", landed
    game.wait_for_visits(1)
    visits = game.tool("list_places", query="visit-", offset=0, include_visits=True)
    assert len(visits) == 1 and visits[0]["body"] == -1, visits
    print("Two-leg route, touchdown and exactly one automatic visit confirmed", flush=True)
    game.change_site(2)
    assert game.state()["body"] == 0
    assert game.tool("set_throttle", percent=20)["throttle_percent"] == 20
    game.server.delayed = True
    late = game.tool("set_throttle", percent=99)
    game.server.delayed = False
    assert "expired" in str(late), late
    assert game.state()["throttle_percent"] == 20
    course = game.tool("set_course", heading_deg=90, clearance_m=65, speed_mps=12)
    assert course["autopilot"] == "heading" and course["target_clearance_m"] == 65, course
    assert game.tool("manoeuvre", action="hold")["autopilot"] == "hold"
    game.key(0x2E)
    assert game.state()["autopilot"] == "manual"
    assert game.tool("manoeuvre", action="land")["autopilot"] == "landing"
    landed = game.reach(lambda s: s["phase"] == "parked", 135)
    assert landed["outcome"] == "landed" and landed["body"] == 0, landed
    game.wait_for_visits(2)
    visits = game.tool("list_places", query="visit-", offset=0, include_visits=True)
    assert {v["body"] for v in visits} == {-1, 0}, visits
    print("Lunar landing, throttle, manual override and persistent visits confirmed", flush=True)
    game.change_site(4)
    assert game.state()["mission_active"]
    game.tool("manoeuvre", action="takeoff")
    mission = game.reach(lambda s: s["phase"] == "flight" and s["outcome"] == "airborne", 180)
    assert mission["mission"]["passengers_aboard"] > 0, mission
    print("Mission departure checklist, boarding and airborne hover confirmed", flush=True)


def check_fighter(game):
    game.agents()
    game.change_site(2)
    assert game.state()["ship"] == "chasseur"
    game.tool("manoeuvre", action="land")
    landed = game.reach(lambda s: s["phase"] == "parked", 100)
    assert landed["outcome"] == "landed", landed
    game.wait_for_visits(1)
    game.tool("manoeuvre", action="takeoff")
    assert game.reach(lambda s: s["autopilot"] == "hold", 80)["clearance_m"] >= 21
    assert len(game.tool("list_places", query="visit-", offset=0, include_visits=True)) == 1
    print("Fighter lunar hull contact, automatic visit and departure confirmed", flush=True)


def check_map(game):
    game.agents()

    def read(layer, radius=0, lat=None, lon=None, place=""):
        return game.tool(
            "read_planet_map", layer=layer, radius_km=radius, latitude=lat, longitude=lon, place=place
        )

    coast = read("coasts")
    edge = coast["nearest_mapped_coast"]
    assert 0 < edge["distance_km"] and 0 <= edge["bearing_deg"] < 360, edge
    assert read("coasts", lat=edge["lat"], lon=edge["lon"])["nearest_mapped_coast"]["distance_km"] < 0.01
    assert game.tool("save_place", name="Repère carte")["created"]
    saved = read("coasts", place="Repère carte")
    assert abs(saved["nearest_mapped_coast"]["distance_km"] - edge["distance_km"]) < 0.02
    assert "error" in read("weather", lat=50)
    assert "error" in read("weather", lat=0, lon=0, place="Repère carte")

    # Compare against the actual cloud texture on disk, using the cubic kernel evaluated by texel distance.
    def validate_clouds(reading):
        data = (ROOT / "x64/Release" / f"meteo-{reading['seed']}.bin").read_bytes()
        magic, seed, width, height = struct.unpack_from("<8sIII", data)
        assert (magic, seed) == (b"EXOMETEO", reading["seed"])
        sky = reading["synoptic_weather"]
        wind = sky["simulation_seconds"] * 12 / 6378000
        x = (0.5 + (math.radians(reading["lon"]) - wind) / (2 * math.pi)) * width - 0.5
        y = (90 - reading["lat"]) / 180 * height - 0.5

        def weight(d):
            d = abs(d)
            return (4 - 6 * d * d + 3 * d**3) / 6 if d < 1 else max(0, 2 - d) ** 3 / 6

        for channel, field in enumerate(
            ("low_cloud_index", "cloud_family_sheet_to_cumulus", "high_cloud_index")
        ):
            total = 0.0
            for row in range(math.floor(y) - 1, math.floor(y) + 3):
                for col in range(math.floor(x) - 1, math.floor(x) + 3):
                    pixel = min(height - 1, max(0, row)) * width + col % width
                    total += data[20 + 4 * pixel + channel] / 255 * weight(col - x) * weight(row - y)
            assert abs(total - sky[field]) < 0.0001, (field, total, sky)

    game.change_site(2)
    weather = read("weather")
    print(
        "Beach observer:",
        weather["origin"],
        weather["local_observation_status"],
        weather["local_observation"],
        flush=True,
    )
    assert weather["local_observation_status"] == "measured", (weather, game.state())
    validate_clouds(weather)
    for longitude in (-180, 180):
        polar = read("weather", lat=80, lon=longitude)
        assert (
            polar["local_observation_status"] == "away_from_observer" and polar["local_observation"] is None
        )
        validate_clouds(polar)
    west = read("overview", lat=45, lon=-180)
    east = read("overview", lat=45, lon=180)
    assert abs(east["map_elevation_m"] - west["map_elevation_m"]) < 0.05
    assert (
        abs(east["nearest_mapped_coast"]["distance_km"] - west["nearest_mapped_coast"]["distance_km"]) < 0.01
    )
    bands = read("temperature", radius=20040)["latitude_bands"]
    assert [(b["south_deg"], b["north_deg"]) for b in bands] == [(n, n + 30) for n in range(-90, 90, 30)]
    assert max(b["pct_of_land_at_least_25c"] or 0 for b in bands[2:4]) > 0
    assert all((b["pct_of_land_at_least_25c"] or 0) == 0 for b in (bands[0], bands[-1]))
    game.change_site(5)
    assert game.state()["body"] == 0
    assert "error" in read("weather")
    from_moon = read("temperature", radius=20040)
    assert from_moon["origin"] == "planet_reference" and from_moon["latitude_bands"] == bands
    assert read("weather", lat=0, lon=0)["local_observation"] is None
    print(
        "PASS: shore contour, saved place, planetary latitude bands, polar clouds and lunar observer.",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scans", help="Existing game scan directory")
    parser.add_argument("--ship", choices=["navette", "chasseur"], default="navette")
    parser.add_argument(
        "--map", action="store_true", help="Validate the geographic readings against native data"
    )
    options = parser.parse_args()
    with (
        tempfile.TemporaryDirectory(prefix="exolune-cockpit-") as directory,
        ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server,
    ):
        server.results = queue.Queue()
        server.delayed = False
        server.requested, server.release = threading.Event(), threading.Event()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        review = (
            "tools/tests/2026-12-06-lecture-carte.txt"
            if options.map
            else "tools/tests/2026-12-05-ordinateur-bord.txt"
        )
        game = Flight(server, Path(directory), options.scans, options.ship, parcours=review)
        try:
            (check_map if options.map else check if options.ship == "navette" else check_fighter)(game)
        finally:
            game.close()
            server.shutdown()
            time.sleep(1)
