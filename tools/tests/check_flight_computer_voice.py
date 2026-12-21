"""Exercise provider switching, real SDK tool calls, audio formats and restart memory on a loopback fixture."""

import asyncio
import gc
import io
import json
import os
import queue
import sys
import tempfile
import threading
import tkinter as tk
import wave
from dataclasses import replace
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import ANY, patch

from check_flight_computer import ROOT, Fixture

sys.path.insert(0, str(ROOT / "tools/ordinateur"))
import cloud
import settings
import worker
from hosted_client import credentials
from openai import AsyncOpenAI


class Deck:
    def __init__(self):
        self.events = []

    def call(self, message):
        self.events.append(message)
        if message == "instruments":
            return 'ok\t{"clearance_m":173.0}'
        return "ok"


def check_settings(directory, name):
    root = tk.Tk()
    root.withdraw()
    errors = []
    saved = {}

    def report_error(_kind, error, _trace):
        errors.append(error)
        root.destroy()

    def edit():
        panel = root.winfo_children()[0]
        service = panel.grid_slaves(row=0, column=1)[0]
        secret = panel.grid_slaves(row=1, column=1)[0]
        secret.insert(0, "discard-on-switch")
        service.set(cloud.LABELS[name])
        service.event_generate("<<ComboboxSelected>>")
        root.update_idletasks()
        assert secret.get() == ""
        details = panel.grid_slaves(row=4)[0]
        assert bool(details.grid_slaves(row=1, column=1)) == (name == "custom")
        url = details.grid_slaves(row=0, column=1)[0]
        url.delete(0, tk.END)
        url.insert(0, "https://gateway.example/v1")
        secret.insert(0, "discard-on-address-change")
        url.insert(tk.END, "/pilot")
        assert secret.get() == ""
        secret.insert(0, "settings-test-key")
        buttons = panel.grid_slaves(row=6)[0].winfo_children()
        next(b for b in buttons if b.cget("text") == "Enregistrer").invoke()

    with (
        patch.dict(os.environ, {"EXOLUNE_COMPUTER_DATA": directory}),
        patch.object(settings.tk, "Tk", return_value=root),
        patch.object(root, "deiconify"),
        patch.object(cloud, "vault_key", side_effect=saved.get),
        patch.object(cloud, "store_key", side_effect=saved.__setitem__),
    ):
        root.report_callback_exception = report_error
        root.after(100, edit)
        root.after(5000, root.destroy)
        settings.settings()
        if errors:
            raise errors[0]
        active, profiles = cloud.configuration()
        assert active == name and profiles[active].key() == "settings-test-key"
        assert profiles[active].base_url == "https://gateway.example/v1/pilot"
        assert "settings-test-key" not in (Path(directory) / "cloud.json").read_text()


async def check(directory):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(6400))
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        server.audio = buffer.getvalue()
        server.delayed = False
        server.command = ("read_instruments", {})
        server.results = queue.Queue()
        serve = threading.Thread(target=server.serve_forever)
        serve.start()
        try:
            deck = Deck()
            loopback = f"http://127.0.0.1:{server.server_port}/v1"
            custom_url = "https://passerelle.example/v1"
            env = {
                "EXOLUNE_COMPUTER_DATA": directory,
                "OPENAI_API_KEY": "direct-test-key",
                "OPENROUTER_API_KEY": "router-test-key",
                "EXOLUNE_COMPUTER_BASE_URL": custom_url,
            }
            vault = {}

            def fixture_client(*, api_key, base_url, **options):
                assert base_url == server.profile.base_url and api_key == server.expected_key
                return AsyncOpenAI(api_key=api_key, base_url=loopback, **options)

            with (
                patch.dict(os.environ, env),
                patch.object(cloud, "vault_key", side_effect=vault.get),
                patch.object(cloud, "store_key", side_effect=vault.__setitem__),
                patch.object(worker, "AsyncOpenAI", side_effect=fixture_client),
                patch.object(worker, "play_wav") as play,
            ):
                os.environ.pop("EXOLUNE_COMPUTER_API_KEY", None)
                os.environ.pop("EXOLUNE_COMPUTER_MODEL", None)
                choices = cloud.presets()
                choices["custom"] = replace(choices["custom"], base_url=custom_url)
                assert choices["custom"].key() is None
                issuer = cloud.RoomProfile(f"http://127.0.0.1:{server.server_port}/cockpit-token")
                choices["livekit"] = issuer
                cloud.save_profile("livekit", choices, issuer, "issuer-test-key")
                server.calls, server.expected_key = [], "issuer-test-key"
                assert await credentials(issuer) == ("wss://example.livekit.cloud", "pilot-ticket")
                assert server.calls == ["/cockpit-token"]
                console = worker.Console(deck)
                for turn, name in enumerate(("openai", "openrouter", "custom"), start=1):
                    server.profile = choices[name]
                    key = "custom-test-key" if name == "custom" else ""
                    cloud.save_profile(name, choices, server.profile, key)
                    server.expected_key = {
                        "openai": "direct-test-key",
                        "openrouter": "router-test-key",
                        "custom": "custom-test-key",
                    }[name]
                    server.calls = []
                    deck.events.clear()
                    await console.run_turn(turn, audio=server.audio)
                    assert "heard\tLis mon altitude." in deck.events and "instruments" in deck.events, (
                        deck.events
                    )
                    assert "answer\tLecture reçue." in deck.events, deck.events
                    dialect = "/v1/responses" if name == "openai" else "/v1/chat/completions"
                    assert server.calls == ["/v1/audio/transcriptions", dialect, dialect, "/v1/audio/speech"]
                    assert server.user_turns == turn and play.call_count == turn
                    if turn > 1:
                        assert any(
                            m["role"] == "assistant" and "Lecture reçue." in str(m["content"])
                            for m in server.prior_messages
                        )
                        assert not any(
                            m.get("role") == "tool" or "tool_calls" in m for m in server.prior_messages
                        )
                    if server.profile.audio_format == "pcm":
                        with wave.open(io.BytesIO(play.call_args.args[0])) as spoken:
                            assert spoken.getframerate() == 24000 and spoken.getnframes() == 4800
                    else:
                        play.assert_awaited_with(server.audio, ANY)

                assert cloud.configuration()[0] == "custom"
                assert replace(choices["custom"], base_url=custom_url + "-other").key() is None
                assert choices["openrouter"].target != choices["openai"].target
                assert set(vault) == {choices["custom"].target, issuer.target}
                assert "test-key" not in (Path(directory) / "cloud.json").read_text()
                console.session.close()
                resumed = worker.Console(deck)
                items = await resumed.session.get_items()
                assert sum(i.get("name") == "read_instruments" for i in items) == 3, items
                assert any("Lis mon altitude." in json.dumps(i, ensure_ascii=False) for i in items)
                assert [v["kind"] for v in resumed.book.recent()] == ["answer", "pilot"] * 3
                resumed.session.close()
        finally:
            server.shutdown()
            serve.join()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="exolune-settings-") as directory:
        check_settings(directory, "custom")
        check_settings(directory, "livekit")
    # Release the two Tk interpreters on their owner thread before the
    # threaded HTTP fixture can trigger collection of the callback cycles.
    gc.collect()
    with tempfile.TemporaryDirectory(prefix="exolune-voice-") as directory:
        asyncio.run(check(directory))
    print(
        "PASS: four service profiles, LiveKit token negotiation, isolated keys, HTTP tools, WAV/PCM and memory."
    )
