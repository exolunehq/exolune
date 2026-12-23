"""Verify local scenario speech without a network, microphone or speaker."""

import asyncio
import io
import queue
import sys
import threading
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ordinateur"))
import announcement
import worker
from check_voice_audio import Device, rms, stereo
from voice_audio import Listener


async def check_bank():
    root = Path(__file__).resolve().parents[2]
    story = (root / "gameplay" / "stories" / "releve.story").read_text(encoding="utf-8")
    lines = [line[4:] for line in story.splitlines() if line.startswith("say ")]
    assert len(set(lines)) == len(announcement._recordings()) > 0
    assert announcement.french_wav(lines[0] + " Une nouvelle phrase.") is None
    for line in lines:
        audio = await asyncio.to_thread(announcement.french_wav, line)
        assert audio, line
        with wave.open(io.BytesIO(audio)) as wav:
            assert wav.getnchannels() == 1 and wav.getsampwidth() == 2
            assert wav.getframerate() == 24000 and wav.getnframes() > wav.getframerate()
            assert any(wav.readframes(wav.getnframes()))
    print(f"Story voice: {len(lines)} lines, {len(set(lines))} distinct recordings.")
    audio = announcement.french_wav(lines[0])
    speaker = Device(samplerate=48000, channels=2)
    endpoint = {"default_samplerate": speaker.rate, "max_output_channels": speaker.channels}
    with (
        patch.object(worker.sd, "query_devices", return_value=endpoint),
        patch.object(worker.sd, "RawOutputStream", return_value=speaker),
        patch.object(worker.sd, "RawInputStream", side_effect=AssertionError),
    ):
        await announcement.play_wav(audio, lambda: Listener("watch", -.29, .72))
    left, right = stereo(b"".join(speaker.writes))
    assert speaker.closed and len(left) > 48000 and rms(left) > rms(right) * 1.25


async def check_poll():
    # Keep the real polling and interrupt logic. Never create a live session.
    commands, polls = queue.Queue(), queue.Queue()
    def call(request):
        assert request in ("poll", "poll_voice")
        polls.put(request)
        item = commands.get(timeout=4)
        if item is None:
            raise StopAsyncIteration
        return item

    console = worker.Console.__new__(worker.Console)
    console.link = SimpleNamespace(call=call)
    console.book = SimpleNamespace(recent=lambda **kw: [])
    console.listener = Listener()
    console.hosted = SimpleNamespace(interrupt=Mock())
    console.microphone = SimpleNamespace(stream=None)
    console.turn, console.voice_turn = None, False
    console.ready = lambda: False
    console.start_turn = Mock()
    started, stopped = asyncio.Event(), asyncio.Event()
    played = []

    async def playback(data, listener):
        played.append((data, listener))
        started.set()
        try:
            await asyncio.Future()
        finally:
            stopped.set()

    async def step(item, expected="poll"):
        commands.put(item)
        assert await asyncio.to_thread(polls.get, True, 3) == expected

    with (
        patch.object(announcement, "french_wav", return_value=b"wav") as synth,
        patch.object(announcement, "play_wav", playback),
    ):
        task = asyncio.create_task(console.poll())
        assert await asyncio.to_thread(polls.get, True, 3) == "poll"
        await step("announcement\tMuet.", "poll_voice")
        await step("wait\twatch -29 70 0")
        synth.assert_not_called()
        watch = "wait\twatch -29 70 80"
        for stop in ("silence", "turn\t21\tOui", "record\t22"):
            started.clear()
            stopped.clear()
            await step("announcement\tBonjour.", "poll_voice")
            await step(watch, "poll_voice")
            await asyncio.wait_for(started.wait(), 2)
            assert played[-1][1]() == Listener("watch", -.29, .70, .8)
            await step("wait\tshuttle 12 0 90", "poll_voice")
            assert played[-1][1]() == Listener("shuttle", .12, 0, .9)
            await step("announcement\tTrop tard.", "poll_voice")
            await step(stop)
            await asyncio.wait_for(stopped.wait(), 2)
        assert len(played) == synth.call_count == 3
        console.start_turn.assert_called_once_with(21, text="Oui")
        assert console.hosted.interrupt.call_count == 2  # Silence leaves the player alone.

        # A fresh announcement must not talk over an existing answer.
        console.turn = asyncio.get_running_loop().create_future()
        await step("announcement\tPendant un échange.")
        assert not console.turn.done()
        console.turn.set_result(None)
        await step(watch)
        assert synth.call_count == 3

        # End cuts even a slow read without waiting for the disk or playing stale bytes.
        entered, release = threading.Event(), threading.Event()
        def delayed(text):
            entered.set()
            release.wait(3)
            return b"stale"
        synth.side_effect = delayed
        await step("announcement\tEn attente.", "poll_voice")
        await step(watch, "poll_voice")
        assert await asyncio.to_thread(entered.wait, 2)
        await step("record\t23")
        release.set()
        synth.side_effect = OSError("Missing voice bank")
        await step("announcement\tTexte seul.", "poll_voice")
        await step(watch)
        assert len(played) == 3
        commands.put(None)
        try:
            await task
        except StopAsyncIteration:
            pass


if __name__ == "__main__":
    asyncio.run(check_poll())
    asyncio.run(check_bank())
    print("Announcements OK: mute, listener changes, interrupt, busy turns and text fallback.")
