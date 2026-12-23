"""Exercise the hosted speech selection with the real plugins and no network request."""
import asyncio
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "ordinateur"))

import hosted_agent as agent
from livekit.plugins import elevenlabs


async def check():
    bank = json.loads((ROOT / "assets/companion/fr/speech.json").read_text(encoding="utf-8"))
    assert bank["voice"] == agent.ELEVEN_VOICE and bank["model"] == "eleven_v4"
    terms = agent.chart_keyterms(["Exolune", "visit-2", "Exolune", "Baie"], "fr-FR")
    assert terms == ["Exolune", "visite", "visite deux", "Baie"]
    assert sum(map(len, agent.chart_keyterms([str(i) * 40 for i in range(40)], "fr"))) <= 1200
    defaults = {"LIVEKIT_API_KEY": "offline", "LIVEKIT_API_SECRET": "offline"}
    for env, model in [
        ({}, agent.INWORLD_MODEL),
        ({"ELEVEN_API_KEY": "offline"}, "eleven_v4_turbo"),
        ({"ELEVEN_API_KEY": "offline", "EXOLUNE_VOICE": "override"}, "eleven_v4_turbo"),
        ({"ELEVENLABS_API_KEY": "offline"}, "eleven_v4_turbo"),
        ({"ELEVEN_API_KEY": "offline", "EXOLUNE_LANGUAGE": "fr-FR"}, "eleven_v4_turbo"),
        ({"ELEVEN_API_KEY": "offline", "EXOLUNE_LANGUAGE": "en-US"}, "eleven_v4_turbo"),
        ({"ELEVEN_API_KEY": "offline", "EXOLUNE_LANGUAGE": "multi"}, "eleven_v4_turbo"),
        ({"ELEVEN_API_KEY": "offline", "EXOLUNE_TTS": "eleven_v4"}, "eleven_v4"),
        ({"ELEVEN_API_KEY": "offline", "EXOLUNE_TTS": agent.INWORLD_MODEL}, agent.INWORLD_MODEL),
    ]:
        with patch.dict(os.environ, defaults | env, clear=True):
            speech = agent.speech_engine()
            try:
                assert speech.model == model
                attrs = agent.speech_attributes(speech)
                assert attrs["exolune.tts"] == model
                if isinstance(speech, elevenlabs.TTS):
                    assert speech._opts.voice_id == env.get("EXOLUNE_VOICE", bank["voice"])
                    expected = None if "EXOLUNE_VOICE" in env else "EXO-Voice 3 FR"
                    assert attrs.get("exolune.voice") == expected
                    assert speech._opts.voice_settings.stability == 0.42
                    language = env.get("EXOLUNE_LANGUAGE", "fr")
                    if language == "multi":
                        assert speech._opts.language is agent.NOT_GIVEN
                    else:
                        assert speech._opts.language.language == language.split("-")[0]
                else:
                    assert model == agent.INWORLD_MODEL and "exolune.voice" not in attrs
            finally:
                await speech.aclose()
    with patch.dict(os.environ, {"EXOLUNE_TTS": "eleven_v4_turbo"}, clear=True):
        try:
            agent.speech_engine()
        except ValueError as exc:
            assert "ELEVEN_API_KEY" in str(exc)
        else:
            raise AssertionError("explicit V4 must not silently switch providers")
    print("PASS: voice identity, synthesis language, provider selection, override and missing key.")


if __name__ == "__main__":
    asyncio.run(check())
