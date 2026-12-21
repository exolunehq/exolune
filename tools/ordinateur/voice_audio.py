"""Local playback only. Neither the microphone nor the agent receives listener data."""

import asyncio
import io
import math
import time
import wave
from array import array
from dataclasses import dataclass, field

import sounddevice as sd
from livekit import rtc


class PlayoutMeter:
    """Local to one console. Keep only the end time of the last audible block."""

    audible_until = 0.

    def observe(self, pcm):
        samples = memoryview(pcm).cast("h")
        # Ignore codec noise below -60 dBFS and bridge gaps between syllables.
        if max(samples, default=0) >= 33 or min(samples, default=0) <= -33:
            self.audible_until = time.monotonic() + .18


@dataclass(frozen=True)
class Listener:
    source: str = "neutral"
    pan: float = 0.0
    enclosure: float = 0.0
    gain: float = 1.0
    meter: PlayoutMeter | None = field(default=None, compare=False, repr=False)

    @classmethod
    def parse(cls, packet, meter=None):
        try:
            source, pan, room, gain = packet.split()
            if source not in PROFILES:
                return None
            pan, room, gain = int(pan), int(room), int(gain)
            if -100 <= pan <= 100 and 0 <= room <= 100 and 0 <= gain <= 100:
                return cls(source, pan / 100, room / 100, gain / 100, meter)
        except ValueError:
            pass
        return None


# Low cut, high cut, direct level, short and medium early reflections.
# The suit is near the ears. A smaller enclosure returns sound sooner.
PROFILES = {
    "neutral": (0, 0, 1.0, 0, 0),
    "helmet": (100, 8600, .97, .010, 0),
    "watch": (290, 4750, .89, 0, 0),
    "rover": (155, 6900, .91, .095, .022),
    "shuttle": (122, 7900, .92, .045, .082),
}


class VoiceRenderer:
    """One continuous mono-to-stereo signal path per utterance."""

    def __init__(self, rate):
        self.rate = rate
        self.controls = None
        self.bass = self.treble = self.reflected = 0.
        self.index = 0
        # The taps stay fixed. Only their gains change during a transition,
        # so a head turn never sweeps the pitch of a delayed syllable.
        self.taps = [round(rate * ms / 1000) for ms in (3.3, 5.2, 9.1, 13.7, 18.9, 24.5, 33.2, 42.6)]
        self.history = [0.] * (self.taps[-1] + 1)
        self.damping = self.coefficient(3100)
        self.slew = 1. - math.exp(-1 / (rate * .045))

    def coefficient(self, hz):
        return 1. - math.exp(-math.tau * hz / self.rate)

    def render(self, data, listener, channels=2):
        pcm = memoryview(data).cast("B").cast("h")
        out = array("h")
        low, high, gain, short, medium = PROFILES[listener.source]
        room = .085 * listener.enclosure if listener.source == "watch" else 0.
        target = (
            self.coefficient(low or 100), self.coefficient(high) if high else 1.,
            gain * (1 - max(0., listener.pan)), gain * (1 + min(0., listener.pan)),
            short, medium, room, listener.gain, float(low != 0),
        )
        hp, lp, left, right, small, cabin, walls, volume, cut = self.controls or target
        bass, treble, dull = self.bass, self.treble, self.reflected
        history, pos, k = self.history, self.index, self.slew
        a, b, c, d, e, f, g, h = self.taps
        mute = listener.gain == 0
        for sample in pcm:
            hp += k * (target[0] - hp)
            lp += k * (target[1] - lp)
            left += k * (target[2] - left)
            right += k * (target[3] - right)
            small += k * (target[4] - small)
            cabin += k * (target[5] - cabin)
            walls += k * (target[6] - walls)
            volume = 0. if mute else volume + k * (target[7] - volume)
            cut += k * (target[8] - cut)
            bass += hp * (sample - bass)
            treble += lp * (sample - cut*bass - treble)
            dull += self.damping * (treble - dull)
            history[pos] = dull
            l = left * treble + small * history[pos-a] + cabin * history[pos-d]
            r = right * treble + small * history[pos-b] + cabin * history[pos-c]
            l += walls * (history[pos-e] + .42 * history[pos-h])
            r += walls * (history[pos-f] + .42 * history[pos-g])
            if channels == 1:
                out.append(max(-32768, min(32767, int(volume * .5 * (l+r)))))
            else:
                out.append(max(-32768, min(32767, int(volume * l))))
                out.append(max(-32768, min(32767, int(volume * r))))
            pos = (pos + 1) % len(history)
        self.controls = hp, lp, left, right, small, cabin, walls, volume, cut
        self.bass, self.treble, self.reflected, self.index = bass, treble, dull, pos
        return out.tobytes()


class VoiceOutput:
    """Open one local device at its native rate. Never modify OS mixer settings."""

    def __init__(self, source_rate):
        device = sd.query_devices(kind="output")
        self.rate = int(device["default_samplerate"])
        self.channels = 2 if device["max_output_channels"] >= 2 else 1
        self.source_rate = source_rate
        self.stream = sd.RawOutputStream(
            samplerate=self.rate, channels=self.channels, dtype="int16", latency="low"
        )
        self.turn = None
        self.transferring = False

    def abort(self):
        self.turn = None
        # A turn becomes inaudible at the next audio block. Never call into
        # the same native stream while its writer is still using the buffer.
        if not self.transferring and self.stream.active:
            self.stream.abort()

    def close(self):
        self.stream.close()

    async def write(self, data, listener, turn):
        if self.turn != turn:
            self.renderer = VoiceRenderer(self.rate)
            self.resampler = None
            if self.source_rate != self.rate:
                self.resampler = rtc.AudioResampler(self.source_rate, self.rate, num_channels=1)
            self.turn = turn
        if data is None:  # Flush a finite file and its last early reflections.
            tail = self.resampler.flush() if self.resampler else ()
            data = b"".join(f.data.tobytes() for f in tail) + bytes(2 * len(self.renderer.history))
        elif self.resampler:
            data = b"".join(f.data.tobytes() for f in self.resampler.push(bytearray(data)))
        if not data:
            return
        if not self.stream.active:
            self.stream.start()
        samples = self.renderer.render(data, listener, self.channels)
        await self.transfer(self.stream.write, samples)
        if self.turn is not None and listener.meter is not None and listener.gain:
            listener.meter.observe(samples)

    async def transfer(self, operation, *args):
        # A cancelled turn must release its pending PortAudio operation
        # before the device can be closed or reused.
        self.transferring = True
        pending = asyncio.create_task(asyncio.to_thread(operation, *args))
        try:
            await asyncio.shield(pending)
        except asyncio.CancelledError:
            self.turn = None
            while not pending.done():
                try:
                    await asyncio.shield(asyncio.gather(pending, return_exceptions=True))
                except asyncio.CancelledError:
                    continue
            if not pending.cancelled():
                pending.exception()
            raise
        finally:
            self.transferring = False
            if self.turn is None:
                self.abort()


def mono_samples(data, width, channels):
    if width == 2 and channels == 1:
        return data
    if width == 1:
        pcm = array("h", ((x - 128) << 8 for x in data))
    elif width == 2:
        pcm = memoryview(data).cast("h")
    else:
        pcm = array("h", (int.from_bytes(data[i:i+width], "little", signed=True) >> (8*(width-2))
                          for i in range(0, len(data), width)))
    if channels == 2:
        pcm = array("h", ((l+r)//2 for l, r in zip(pcm[::2], pcm[1::2])))
    return pcm.tobytes()


async def play_wav(data, listener):
    try:
        wav = wave.open(io.BytesIO(data), "rb")
    except (wave.Error, EOFError) as error:
        raise ValueError("Format audio de la réponse incompatible.") from error
    with wav:
        rate, channels, width = wav.getframerate(), wav.getnchannels(), wav.getsampwidth()
        if channels not in (1, 2) or width not in (1, 2, 3, 4) or not 8000 <= rate <= 192000:
            raise ValueError("Format audio de la réponse incompatible.")
        output = VoiceOutput(rate)
        try:
            while frames := wav.readframes(rate // 50):
                await output.write(mono_samples(frames, width, channels), listener(), "file")
            if output.turn:
                await output.write(None, listener(), "file")
                await output.transfer(output.stream.stop)
        finally:
            output.close()
