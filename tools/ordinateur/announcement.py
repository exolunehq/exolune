"""Local French scenario announcements. The game has already displayed the line."""

import asyncio
import io
import wave
from collections import deque

from voice_audio import play_wav


def _speech(text):
    # Keep COM objects on the synthesis thread and release them before CoUninitialize.
    from win32com.client import DispatchEx

    speaker = DispatchEx("SAPI.SpVoice")
    voices = speaker.GetVoices("Language=40C")  # Installed French desktop voices.
    if not voices.Count:
        return None
    stream = DispatchEx("SAPI.SpMemoryStream")
    stream.Format.Type = 22  # SAFT22kHz16BitMono
    speaker.AudioOutputStream = stream
    speaker.Voice = voices.Item(0)
    speaker.Speak(text, 16)  # SVSFIsNotXML. Only speak plain text to the memory stream.
    fmt = stream.Format.GetWaveFormatEx()
    if fmt.FormatTag != 1 or fmt.BitsPerSample != 16 or fmt.Channels != 1:
        return None
    data = io.BytesIO()
    with wave.open(data, "wb") as wav:
        wav.setparams((1, 2, fmt.SamplesPerSec, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(stream.GetData()))
    return data.getvalue()


def french_wav(text):
    # pywin32 is optional. Its absence must not break the companion's normal startup.
    import pythoncom

    pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
    try:
        return _speech(text)
    finally:
        pythoncom.CoUninitialize()


class Announcements:
    """Short, interruptible queue shared by all profiles, independent of user turns."""

    def __init__(self, listener):
        self.listener = listener
        self.pending = deque(maxlen=3)
        self.current = None
        self.playback = asyncio.Lock()

    @property
    def active(self):
        return bool(self.pending) or (self.current is not None and not self.current.done())

    def stop(self):
        self.pending.clear()
        if self.current is not None:
            self.current.cancel()
            self.current = None

    def advance(self):
        # Wait for the first native listener packet, including the game's mute state.
        if not self.pending or (self.current is not None and not self.current.done()):
            return
        text = self.pending.popleft()
        if self.listener().gain:
            self.current = asyncio.create_task(self._play(text))

    async def _play(self, text):
        try:
            audio = await asyncio.to_thread(french_wav, text)
            async with self.playback:
                if audio and self.listener().gain:
                    await play_wav(audio, self.listener)
        except Exception:
            # Missing SAPI, voice or output device. Keep the existing on-screen text.
            return
