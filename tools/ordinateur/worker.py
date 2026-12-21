"""One interactive text/voice turn at a time, with interruptible local announcements."""

import asyncio
import io
import re
import subprocess
import sys
import time
import wave
from dataclasses import replace
from pathlib import Path

import sounddevice as sd
from announcement import Announcements
from voice_audio import Listener, PlayoutMeter, play_wav
from bridge import Bridge, data_dir
from cloud import LABELS, OPENROUTER, configuration
from hosted_client import HostedClient, VoiceFrames
from logbook import Logbook
from openai import APIConnectionError, APIStatusError, AsyncOpenAI
from pilot import Cockpit, CockpitSession, respond


class Microphone:
    def __init__(self):
        self.stream = None
        self.frames = bytearray()
        self.started = 0.0
        self.rate = 0

    def start(self, on_samples=None):
        self.frames.clear()
        self.rate = int(sd.query_devices(kind="input")["default_samplerate"])

        def capture(data, frames, timing, status):
            if on_samples:
                on_samples(bytes(data))
            elif len(self.frames) + len(data) <= self.rate * 2 * 60:
                self.frames.extend(data)

        self.stream = sd.RawInputStream(samplerate=self.rate, channels=1, dtype="int16", callback=capture)
        try:
            self.stream.start()
        except sd.PortAudioError:
            self.stream.close()
            self.stream = None
            raise
        self.started = time.monotonic()

    def stop(self, discard=False):
        if self.stream is None:
            return None
        try:
            self.stream.stop()
        finally:
            self.stream.close()
            self.stream = None
        if discard:
            self.frames.clear()
            return None
        if len(self.frames) < self.rate * 2 * 0.18:
            raise ValueError("Maintenez la touche Fin pendant la demande.")
        audio = io.BytesIO()
        with wave.open(audio, "wb") as wav:
            wav.setparams((1, 2, self.rate, 0, "NONE", "not compressed"))
            wav.writeframes(self.frames)
        self.frames.clear()
        return audio.getvalue()


async def transcribe(client, profile, audio):
    value = await client.audio.transcriptions.create(
        model=profile.transcription, file=("cockpit.wav", audio, "audio/wav")
    )
    return value.text.strip()


async def synthesize(client, profile, message):
    pcm = profile.audio_format == "pcm"
    extra = {}
    if pcm and profile.base_url == OPENROUTER and profile.speech.startswith("elevenlabs/"):
        extra["provider"] = {"options": {"elevenlabs": {"output_format": "pcm_24000"}}}
    value = await client.audio.speech.create(
        model=profile.speech,
        voice=profile.voice,
        input=message[:4000],
        response_format=profile.audio_format,
        extra_body=extra or None,
    )
    data = value.content
    if not pcm or data.startswith(b"RIFF"):
        if not (data.startswith(b"RIFF") and data[8:12] == b"WAVE"):
            raise ValueError("Le service vocal n’a pas renvoyé un fichier WAV.")
        return data
    mime = value.response.headers.get("content-type", "").lower()
    if (
        not data
        or len(data) % 2
        or mime.split(";")[0] not in ("audio/pcm", "audio/raw", "application/octet-stream")
    ):
        raise ValueError("Le service vocal n’a pas renvoyé le flux PCM demandé.")
    rate = re.search(r"(?:^|;)\s*rate=(\d+)", mime)
    sample_rate = int(rate[1]) if rate else 24000
    if not 8000 <= sample_rate <= 192000:
        raise ValueError("La fréquence audio du service est invalide.")
    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        wav.writeframes(data)
    return audio.getvalue()


class VoiceIndicator:
    """Optional window feedback. The audio path never calls the bridge."""

    def __init__(self):
        self.meter = PlayoutMeter()
        self.sent = 0
        self.refresh = 0.

    async def update(self, console):
        now = time.monotonic()
        if console.microphone.stream is not None:
            code = 1
        elif console.listener.gain and now < self.meter.audible_until:
            code = 3
        elif console.voice_turn and console.turn and not console.turn.done():
            code = 2
        else:
            code = 0
        if code == self.sent and (not code or now < self.refresh):
            return
        try:
            response = await asyncio.to_thread(console.link.call, f"voice_state\t{code}")
        except ConnectionError:
            # A timeout may happen after delivery. Resync on the next successful poll.
            self.sent = None
            return
        if response == "ok":
            self.sent = code
            self.refresh = now + .6


class Console:
    def __init__(self, link):
        self.link = link
        self.book = Logbook(data_dir())
        self.session = CockpitSession("pilot", str(data_dir() / "conversations.sqlite3"))
        self.microphone = Microphone()
        self.listener = Listener()
        self.voice_turn = False
        self.hosted = HostedClient(link, self.book, self.session, self.show, listener=lambda: self.listener)
        self.live_voice = None
        self.turn = None
        self.turn_lock = asyncio.Lock()
        self.settings_task = None
        self.record_epoch = 0

    def show(self, verb, message):
        self.link.call(verb + "\t" + message)

    def ready(self):
        try:
            name, profiles = configuration()
            has_key = bool(profiles[name].base_url) if name == "livekit" else bool(profiles[name].key())
            hint = "Prêt · Texte et voix" if has_key else "Ctrl+K · Configurez la connexion au service"
            self.show("status", f"{LABELS[name]} · {hint}")
            return has_key
        except (ValueError, OSError):
            self.show("status", "Ctrl+K · Vérifiez le profil du service cloud.")
            return False

    async def open_settings(self):
        try:
            dialog = await asyncio.create_subprocess_exec(
                sys.executable,
                "-E",
                str(Path(__file__).with_name("settings.py")),
                str(self.link.window),
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            if await dialog.wait():
                self.show("answer", "Réglages indisponibles. Vérifiez le composant Tcl/Tk de Python.")
        except OSError:
            self.show("answer", "Impossible d’ouvrir les réglages cloud.")
        finally:
            self.ready()

    async def run_turn(self, epoch, text="", audio=None, voice=None, selected=None):
        rejected_key = interrupted = False
        try:
            if selected:
                name, profile = selected
            else:
                name, profiles = configuration()
                profile = profiles[name]
            if name == "livekit":
                if profile.base_url:
                    await self.hosted.run(profile, epoch, text, voice)
                else:
                    self.show("answer", "Configurez LiveKit avec Ctrl+K. Les boutons locaux restent accessibles.")
                return
            if self.hosted.room:
                await self.hosted.close()
            key = profile.key()
            if not key:
                self.show("answer", "Ajoutez la clé du service avec Ctrl+K. Les boutons locaux restent accessibles.")
                return
            async with AsyncOpenAI(
                api_key=key, base_url=profile.base_url, timeout=35, max_retries=1
            ) as client:
                if audio is not None:
                    self.show("status", "Transcription…")
                    text = await transcribe(client, profile, audio)
                    if not text:
                        raise ValueError("Aucune parole reconnue.")
                    self.show("heard", text)
                self.book.log("pilot", text)
                self.show("status", "Consultation du bord…")
                answer = await respond(
                    client, profile, Cockpit(self.link, self.book, epoch, text), self.session, text
                )
                self.book.log("answer", answer)
                self.show("answer", answer)
                if audio is not None:
                    self.show("status", "Réponse vocale…")
                    speech = await synthesize(client, profile, answer)
                    await play_wav(speech, lambda: self.listener)
        except asyncio.CancelledError:
            interrupted = True
            raise
        except APIStatusError as error:
            code = getattr(error, "code", None)
            rejected_key = error.status_code == 401
            self.show(
                "answer",
                f"Clé refusée par {LABELS[name]} (HTTP 401). Ouvrez Ctrl+K pour la remplacer."
                if rejected_key
                else f"Service cloud indisponible (HTTP {error.status_code}, {code or 'API'}).",
            )
        except APIConnectionError:
            self.show("answer", "Connexion au service cloud interrompue.")
        except asyncio.TimeoutError:
            self.show(
                "answer", "Délai dépassé. Vérifiez la connexion et la disponibilité de l’agent hébergé."
            )
        except Exception as error:  # noqa: BLE001 - isolate a failed turn from the cockpit service
            # Provider exceptions can contain request headers or data. Only display controlled local errors.
            self.show(
                "answer",
                str(error) if type(error) is ValueError else f"Échec du traitement ({type(error).__name__}).",
            )
        finally:
            if rejected_key:
                self.show("status", "Ctrl+K · Clé API à remplacer")
            elif not interrupted:
                self.ready()

    def interrupt(self):
        self.hosted.interrupt()
        if self.turn and not self.turn.done():
            self.turn.cancel()
        self.turn = None
        if self.microphone.stream is not None:
            self.microphone.stop(discard=True)
            if self.live_voice:
                self.live_voice.end(discard=True)
                self.live_voice = None

    def start_turn(self, epoch, **inputs):
        self.voice_turn = inputs.get("voice") is not None or inputs.get("audio") is not None

        async def run():
            # The replacement microphone already captures while the old SDK turn finishes cancelling.
            async with self.turn_lock:
                await self.run_turn(epoch, **inputs)

        self.turn = asyncio.create_task(run())

    async def poll(self, welcome=False):
        # Keep the new briefing visible. Prior dialogue stays in the conversation store.
        for item in reversed([] if welcome else self.book.recent(limit=6)):
            if item["kind"] in ("pilot", "answer"):
                self.show("heard" if item["kind"] == "pilot" else "answer", item["entry"])
        self.ready()
        # Older games send plain "wait". Both a voice capability packet and
        # a scenario announcement imply support for live listener updates.
        has_listener = False
        indicator = None
        announcements = Announcements(lambda: self.listener)
        while True:
            playing = self.voice_turn and self.turn and not self.turn.done()
            request = "poll_voice" if (has_listener and playing) or announcements.active else "poll"
            try:
                packet = await asyncio.to_thread(self.link.call, request)
            except ConnectionError:
                announcements.stop()
                # The game owns our Windows job. Wait for its next frame without
                # replaying an order that may already have reached the ship.
                await asyncio.sleep(.25)
                continue
            op, _, rest = packet.partition("\t")
            recording = self.microphone.stream is not None
            try:
                if op in ("turn", "record", "silence"):
                    announcements.stop()
                if op == "announcement":
                    if rest.strip() and not recording and (not self.turn or self.turn.done()):
                        announcements.pending.append(rest)
                elif op == "event":
                    self.book.log("event", rest)
                elif op == "settings":
                    if self.settings_task is None or self.settings_task.done():
                        self.show("status", "Réglages des services IA ouverts.")
                        self.settings_task = asyncio.create_task(self.open_settings())
                elif op == "turn":
                    self.interrupt()
                    epoch, text = rest.split("\t", 1)
                    self.start_turn(int(epoch), text=text)
                elif op == "record" and not recording:
                    self.interrupt()
                    if not self.ready():
                        continue
                    self.record_epoch = int(rest)
                    name, profiles = configuration()
                    if name == "livekit":
                        voice = VoiceFrames()
                        self.microphone.start(voice.capture)
                        self.live_voice = voice
                        voice.rate = self.microphone.rate
                        self.start_turn(self.record_epoch, voice=voice, selected=(name, profiles[name]))
                    else:
                        self.microphone.start()
                    self.show("status", "Micro ouvert · Relâchez Fin pour transmettre")
                elif (
                    recording
                    and self.live_voice
                    and (op in ("discard", "release") or time.monotonic() - self.microphone.started >= 60)
                ):
                    self.microphone.stop(discard=True)
                    self.live_voice.end(discard=op == "discard")
                    self.live_voice = None
                elif recording and op == "discard":
                    self.microphone.stop(discard=True)
                    self.ready()
                elif recording and (op == "release" or time.monotonic() - self.microphone.started >= 60):
                    audio = self.microphone.stop()
                    self.start_turn(self.record_epoch, audio=audio)
            except (ValueError, sd.PortAudioError) as error:
                self.show("answer", f"Microphone : {error}")
                self.ready()
            if op == "wait":
                # The first response can already carry a listener for a local announcement.
                if rest.endswith("+state"):
                    rest = rest.removesuffix("+state")
                    if indicator is None:
                        indicator = VoiceIndicator()
                        self.listener = replace(self.listener, meter=indicator.meter)
                if rest == "voice":
                    has_listener = True
                elif listener := Listener.parse(rest, self.listener.meter):
                    self.listener = listener
                    announcements.advance()
            if indicator is not None:
                await indicator.update(self)
            if op == "wait":
                active = recording or announcements.active or (self.turn and not self.turn.done())
                await asyncio.sleep(0.04 if active else 0.15)


if __name__ == "__main__":
    welcome = sys.argv[-1:] == ["--welcome"]
    if welcome:
        sys.argv.pop()
    asyncio.run(Console(Bridge(*sys.argv[1:])).poll(welcome=welcome))
