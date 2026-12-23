"""Local French scenario announcements. The game has already displayed the line."""

import asyncio
import hashlib
import json
from collections import deque
from functools import lru_cache
from pathlib import Path

from voice_audio import play_wav


BANK = Path(__file__).resolve().parents[2] / "assets" / "companion" / "fr"


@lru_cache(maxsize=1)
def _recordings():
    manifest = json.loads((BANK / "speech.json").read_text(encoding="utf-8"))
    return {entry["text_sha256"]: BANK / (name + ".wav") for name, entry in manifest["clips"].items()}


def french_wav(text):
    """Match the exact authored line, never a scene number or a partial transcription."""
    try:
        path = _recordings().get(hashlib.sha256(text.encode("utf-8")).hexdigest())
        return path.read_bytes() if path else None
    except (OSError, KeyError, ValueError):
        return None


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
            # Missing recording or output device. Keep the existing on-screen text.
            return
