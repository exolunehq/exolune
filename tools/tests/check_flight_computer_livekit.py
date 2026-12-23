"""Use a private room and test instruments to check two modalities, native tool forwarding and returned speech."""

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from contextlib import AsyncExitStack
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ordinateur"))
from cloud import RoomProfile
from hosted_client import HostedClient, VoiceFrames, project_ticket
from logbook import Logbook
from pilot import CockpitSession


class Deck:
    def __init__(self):
        self.orders = []

    def call(self, message):
        self.orders.append(message)
        if message == "instruments":
            return 'ok\t{"clearance_m":173,"at_helm":true,"phase":"flight","throttle_percent":0,"seed":0}'
        if message.startswith("throttle 27 "):
            return "ok\t" + json.dumps({"throttle_percent": float(message.split()[-1]), "phase": "flight"})
        return "error\tunknown test command"


async def test_worker(stack, url):
    """Register the production flight entry point with Cloud under a private test dispatch name."""
    from hosted_agent import flight
    from livekit.agents import AgentServer

    cli = shutil.which("lk") or Path(os.environ["LOCALAPPDATA"]) / "Exolune/livekit-tools/lk/lk.exe"
    project = urlsplit(url).hostname.removesuffix(".livekit.cloud")
    admin = await asyncio.to_thread(
        subprocess.check_output,
        [cli, "app", "env", "--subdomain", project],
        stderr=subprocess.DEVNULL,
        text=True,
    )
    env = {}
    for line in admin.splitlines():
        name, _, value = line.partition("=")
        if name in ("LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "LIVEKIT_URL"):
            env[name] = value.strip().strip('"')
    assert env["LIVEKIT_URL"].rstrip("/") == url
    stack.enter_context(patch.dict(os.environ, env))
    name = "exolune-review-" + uuid4().hex
    worker = AgentServer(host="127.0.0.1", port=0, num_idle_processes=0, max_retry=1)
    worker.rtc_session(flight, agent_name=name)
    ready = asyncio.get_running_loop().create_future()
    worker.once("worker_registered", lambda *_: ready.set_result(True))
    running = asyncio.create_task(worker.run(devmode=True))

    async def stop_worker():
        await worker.aclose()
        await running

    stack.push_async_callback(stop_worker)
    done, _ = await asyncio.wait([running, ready], timeout=30, return_when=asyncio.FIRST_COMPLETED)
    if running in done:
        await running
    if ready not in done:
        raise TimeoutError("LiveKit did not register the test worker")
    token = await project_ticket(url, name)
    stack.enter_context(patch.dict(os.environ, {"EXOLUNE_LIVEKIT_URL": url, "EXOLUNE_LIVEKIT_TOKEN": token}))


def native_flight(directory, scans):
    from check_flight_computer import Flight, until

    game = Flight(None, directory, scans, "navette")
    try:
        game.agents()
        game.type_order("Mémorise ma position actuelle sous le nom exact « Balise LiveKit », puis décolle.")
        until(game.answered, 160, "hosted reply inside the native cockpit")
        book = Logbook(directory)
        with book.connect() as db:
            place = db.execute("SELECT * FROM bookmarks WHERE name='Balise LiveKit'").fetchone()
        assert place and place["body"] == -1, place
        assert abs(place["lat"] + 11.00334) < 0.01 and abs(place["lon"] - 63.67913) < 0.01, dict(place)
        orders = book.recent("takeoff")
        assert any(
            row["kind"] == "flight" and row["entry"].get("readback", {}).get("autopilot") == "departure"
            for row in orders
        ), orders
        print(
            f"PASS: native cockpit saved {place['name']} at {place['lat']:.5f}, {place['lon']:.5f}"
            " and the ship accepted takeoff.",
            flush=True,
        )
    finally:
        game.close()


async def check(options, directory):
    if options.native:
        async with AsyncExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {"EXOLUNE_LIVEKIT_URL": options.url}))
            if options.development_worker:
                await test_worker(stack, options.url)
            await asyncio.to_thread(native_flight, directory, options.scans)
        return
    deck = Deck()
    book = Logbook(directory)
    memory = CockpitSession("test", str(directory / "conversation.sqlite3"))
    sound = []
    events = []

    def show(op, text):
        events.append((op, text))
        print(op, text, flush=True)

    client = HostedClient(
        deck, book, memory, show, audio_sink=lambda frame: sound.append(max(abs(x) for x in frame.data))
    )
    async with AsyncExitStack() as stack:
        stack.callback(memory.close)
        if options.development_worker:
            await test_worker(stack, options.url)
        stack.push_async_callback(client.close)
        profile = RoomProfile(options.url)
        await client.run(
            profile, 26, text="Lis avec tes instruments ma hauteur au-dessus du terrain, en mètres."
        )
        assert "instruments" in deck.orders and any(k == "answer" for k, _ in events), events
        room, agent = client.room, client.agent
        attrs = room.remote_participants[agent].attributes
        model = attrs.get("exolune.tts", "")
        if options.expect_voice:
            assert attrs.get("exolune.voice") == options.expect_voice, attrs.get("exolune.voice")
        if options.expect_tts:
            assert model == options.expect_tts, (model, options.expect_tts)
        print("Hosted synthesis:", model or "unreported", attrs.get("exolune.voice", ""))
        voice = VoiceFrames()
        with wave.open(str(options.wav), "rb") as wav:
            assert wav.getnchannels() == 1 and wav.getsampwidth() == 2
            voice.rate = wav.getframerate()
            while data := wav.readframes(voice.rate // 50):
                voice.queue.put_nowait(data)
        voice.end()
        await client.run(profile, 27, voice=voice)
        assert client.room is room and client.agent == agent
        assert any(k == "heard" and v.strip() for k, v in events), events
        assert sum(k == "answer" for k, _ in events) == 2, events
        assert any(o.startswith("throttle 27 ") and float(o.split()[-1]) == 27 for o in deck.orders), (
            deck.orders
        )
        assert sound and max(sound) > 150, "No audible speech came back over the agent's WebRTC track"
        assert len(await memory.get_items()) == 4
        print(
            "PASS: same room and agent, written and spoken orders, two tool readbacks and audible WebRTC reply."
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Cockpit token endpoint or linked project's wss address")
    parser.add_argument("--expect-voice", help="Require this named voice on the connected worker")
    parser.add_argument("--expect-tts", help="Require this synthesis model on the connected worker")
    parser.add_argument("--wav", type=Path, help="Mono 16-bit WAV asking for 27 percent throttle")
    parser.add_argument(
        "--development-worker", action="store_true", help="Run the agent loop in the test process"
    )
    parser.add_argument(
        "--native", action="store_true", help="Submit a bookmark and takeoff via the actual game"
    )
    parser.add_argument("--scans", help="Existing game scan directory for native flight")
    args = parser.parse_args()
    if not args.native and not args.wav:
        parser.error("--wav is required for the voice test")
    with tempfile.TemporaryDirectory(prefix="exolune-livekit-test-") as path:
        asyncio.run(check(args, Path(path)))
