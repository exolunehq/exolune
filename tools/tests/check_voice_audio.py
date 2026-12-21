"""Exercise local and RTC playout without a microphone, speaker or network."""

import asyncio
import io
import math
import sys
import threading
import wave
from array import array
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ordinateur"))

import hosted_client
import voice_audio
import worker
from voice_audio import Listener, VoiceRenderer

RATE = 48000


def tone(hz, seconds=.2, level=15500):
    return array("h", (round(level*math.sin(2*math.pi*i*hz/RATE))
                       for i in range(round(RATE*seconds)))).tobytes()


def rms(channel):
    return math.sqrt(sum(x*x for x in channel) / len(channel))


def stereo(pcm):
    samples = memoryview(pcm).cast("h")
    return samples[::2], samples[1::2]


def check_filters():
    assert Listener.parse("rover -31 50 82") == Listener("rover", -.31, .5, .82)
    for packet in ("", "voice", "wait", "bad 0 0 0", "watch 0 120 0", "rover NaN 0 1"):
        assert Listener.parse(packet) is None
    data = tone(730)
    rendered = {}
    for mode in voice_audio.PROFILES:
        listener = Listener(mode)
        single = VoiceRenderer(RATE).render(data, listener)
        rendered[mode] = single
        chunks = VoiceRenderer(RATE)
        assert b"".join(chunks.render(data[k:k+640], listener)
                        for k in range(0, len(data), 640)) == single
        assert rms(stereo(single)[0]) > 6500
        assert not any(chunks.render(data, Listener(mode, gain=0)))
    assert len(set(rendered.values())) == len(voice_audio.PROFILES)
    assert stereo(rendered["neutral"])[0].tobytes() == data
    assert stereo(rendered["helmet"])[0] != stereo(rendered["watch"])[0]
    # The watch transducer attenuates bass. Spatial reflections decay
    # completely and do not leave a second voice between utterances.
    low = tone(85)
    assert rms(stereo(VoiceRenderer(RATE).render(low, Listener("watch")))[0]) < .6 * rms(
        stereo(VoiceRenderer(RATE).render(low, Listener("helmet")))[0])
    impulse = array("h", [30000]).tobytes() + bytes(8000)
    dry = stereo(VoiceRenderer(RATE).render(impulse, Listener("watch")))[0]
    room = stereo(VoiceRenderer(RATE).render(impulse, Listener("watch", enclosure=1)))[0]
    assert not any(dry[700:]) and any(room[700:]) and not any(room[2500:])
    renderer = VoiceRenderer(RATE)
    left, right = stereo(renderer.render(data, Listener("shuttle", -.45)))
    assert rms(left) > 1.4 * rms(right)
    prev = left[-1]
    left, right = stereo(renderer.render(data, Listener("rover", .45)))
    assert abs(left[0] - prev) < 2000 and rms(left[-1000:]) < .7 * rms(right[-1000:])


class Device:
    def __init__(self, *, samplerate, channels, **kwargs):
        self.rate = samplerate
        self.channels = channels
        self.active = self.closed = self.aborted = False
        self.writes = []

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def abort(self):
        self.aborted = True
        self.stop()

    def close(self):
        self.closed = True

    def write(self, data):
        assert self.active and not self.closed
        self.writes.append(data)


async def check_output():
    devices = []
    def open_device(**kwargs):
        devices.append(Device(**kwargs))
        return devices[-1]

    endpoint = {"default_samplerate": RATE, "max_output_channels": 2}
    with (
        patch.object(voice_audio.sd, "query_devices", return_value=endpoint),
        patch.object(voice_audio.sd, "RawOutputStream", side_effect=open_device),
        patch.object(voice_audio.sd, "RawInputStream", side_effect=AssertionError),
    ):
        # A local 24 kHz WAV is decoded, resampled and mixed in 20 ms blocks.
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as file:
            file.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            file.writeframes(tone(1500))
        watch = voice_audio.PlayoutMeter()
        await voice_audio.play_wav(buffer.getvalue(), lambda: Listener("watch", -.29, meter=watch))
        assert watch.audible_until > 0
        speaker = devices[-1]
        assert speaker.closed and not speaker.active
        l, r = stereo(b"".join(speaker.writes))
        assert .40*RATE <= len(l) < .45*RATE and rms(l) > rms(r)

        radio = voice_audio.PlayoutMeter()
        assert radio.audible_until == 0
        mood = Listener("helmet", meter=radio)
        events = []
        client = hosted_client.HostedClient(None, None, None, lambda *args: events.append(args),
                                            listener=lambda: mood)
        client.agent, client.voice, client.turn = "assistant", True, "first"
        class Incoming:
            async def __aiter__(self):
                nonlocal mood
                for n in range(15):
                    if n == 4:
                        mood = Listener("rover", .45, meter=radio)
                    yield SimpleNamespace(frame=SimpleNamespace(data=memoryview(tone(700, .02)).cast("h")))
                client.interrupt()
                yield SimpleNamespace(frame=SimpleNamespace(data=bytes(1920)))

            async def aclose(self):
                pass

        with patch.object(hosted_client.rtc.AudioStream, "from_track", return_value=Incoming()):
            await client.listen(None, client.agent)
        assert radio.audible_until > 0
        speaker = devices[-1]
        assert speaker.aborted and speaker.closed and not events and len(speaker.writes) == 15
        l, r = stereo(speaker.writes[0])
        assert abs(rms(l) - rms(r)) < 100
        l, r = stereo(speaker.writes[-1])
        assert rms(r) > rms(l) * 1.4
        endpoint["max_output_channels"] = 1
        await voice_audio.play_wav(buffer.getvalue(), Listener)
        assert devices[-1].channels == 1
        assert len(b"".join(devices[-1].writes)) * 2 == len(b"".join(devices[0].writes))
        muted = voice_audio.PlayoutMeter()
        await voice_audio.play_wav(buffer.getvalue(), lambda: Listener(gain=0, meter=muted))
        assert muted.audible_until == 0

        # Interrupt while a device is still draining the local file.
        started = threading.Event()
        released = threading.Event()
        def drain(device):
            started.set()
            assert released.wait(2)
            assert not device.closed

        def abort(device):
            assert released.is_set(), "Abort raced native drain"
            device.aborted = True

        with patch.object(Device, "stop", drain), patch.object(Device, "abort", abort):
            task = asyncio.create_task(voice_audio.play_wav(buffer.getvalue(), Listener))
            assert await asyncio.to_thread(started.wait, 2)
            task.cancel()
            await asyncio.sleep(.01)
            assert not devices[-1].closed and not devices[-1].aborted
            released.set()
            await asyncio.gather(task, return_exceptions=True)
            assert task.cancelled() and devices[-1].aborted and devices[-1].closed


async def check_indicator():
    now = 0.
    clock = SimpleNamespace(monotonic=lambda: now)
    codes = []

    def report(request):
        codes.append(request)
        if len(codes) == 1:
            raise ConnectionError
        return "ok"

    lamp = worker.VoiceIndicator()
    console = SimpleNamespace(
        link=SimpleNamespace(call=report), microphone=SimpleNamespace(stream=None),
        listener=Listener(meter=lamp.meter), voice_turn=False, turn=asyncio.get_running_loop().create_future(),
    )
    with patch.object(worker, "time", clock), patch.object(voice_audio, "time", clock):
        await lamp.update(console)  # text only
        console.microphone.stream = object()
        await lamp.update(console)
        await lamp.update(console)  # resync
        now = .45
        await lamp.update(console)
        now = .65
        await lamp.update(console)  # heartbeat
        console.microphone.stream = None
        console.voice_turn = True
        lamp.meter.observe(bytes(100))
        await lamp.update(console)
        lamp.meter.observe(array("h", [-500]).tobytes())
        await lamp.update(console)
        console.turn.set_result(None)
        now = .72
        await lamp.update(console)
        now = .90
        await lamp.update(console)  # speech ended
        lamp.meter.observe(tone(930, .02))
        await lamp.update(console)  # local announcement outside an interactive turn
        console.listener = Listener(gain=0, meter=lamp.meter)
        await lamp.update(console)
        now = 50.
        await lamp.update(console)  # no heartbeat at rest
    assert codes == [f"voice_state\t{code}" for code in (1, 1, 1, 2, 3, 0, 3, 0)], codes


async def check_poll():
    class Finished(Exception):
        pass
    for legacy in (False, True):
        calls = []
        def message(request):
            calls.append(request)
            if len(calls) == 1:
                return "wait" if legacy else "wait\tvoice"
            if len(calls) == 2:
                # The first poll at a new site can time out during a cold load.
                raise ConnectionError
            if len(calls) == 3:
                return "wait" if legacy else "wait\twatch -29 73 60"
            raise Finished
        console = SimpleNamespace(
            book=SimpleNamespace(recent=lambda **kw: []), ready=lambda: None,
            link=SimpleNamespace(call=message), turn=asyncio.get_running_loop().create_future(),
            microphone=SimpleNamespace(stream=None), listener=Listener(), live_voice=None, voice_turn=True,
        )
        try:
            await worker.Console.poll(console)
        except Finished:
            pass
        assert calls == ["poll"] + (["poll"] if legacy else ["poll_voice"]) * 3
        assert console.listener == (Listener() if legacy else Listener("watch", -.29, .73, .60))

    for first in ("voice", "watch -29 73 60"):
        replies = iter(["wait\t" + first + "+state", "wait\trover 20 0 90+state"])
        def negotiated(request):
            if request == "voice_state\t2":
                return "ok"
            assert request in ("poll", "poll_voice")
            packet = next(replies, None)
            if not packet:
                raise Finished
            return packet
        console.link = SimpleNamespace(call=negotiated)
        console.listener = Listener()
        try:
            await worker.Console.poll(console)
        except Finished:
            pass
        assert console.listener == Listener("rover", .2, 0, .90) and console.listener.meter


if __name__ == "__main__":
    check_filters()
    asyncio.run(check_output())
    asyncio.run(check_indicator())
    asyncio.run(check_poll())
    print("Voice playback OK: local WAV, RTC, source transitions, interruption, mono, activity and legacy bridge.")
