"""One cloud endpoint and one endpoint-bound credential for a complete cockpit turn."""

import hashlib
import json
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit, urlunsplit

from bridge import data_dir, store_key, vault_key

OPENAI = "https://api.openai.com/v1"
OPENROUTER = "https://openrouter.ai/api/v1"
LABELS = {
    "livekit": "LiveKit Cloud",
    "openrouter": "OpenRouter",
    "openai": "OpenAI",
    "custom": "Passerelle personnalisée",
}


def canonical_url(value):
    value = value.strip().rstrip("/")
    parts = urlsplit(value)
    if not parts.hostname or parts.username is not None or parts.query or parts.fragment:
        raise ValueError("Indiquez l’adresse de base du service, sans identifiants ni paramètres.")
    if (
        "\\" in value
        or any(c.isspace() or ord(c) < 32 for c in value)
        or any(p in (".", "..") for p in parts.path.split("/"))
    ):
        raise ValueError("L’adresse du service est invalide.")
    host = parts.hostname.lower()
    if parts.scheme != "https" and not (parts.scheme == "http" and host in ("127.0.0.1", "::1", "localhost")):
        raise ValueError("La passerelle cloud doit utiliser HTTPS.")
    port = parts.port
    authority = f"[{host}]" if ":" in host else host
    if port is not None and port != (443 if parts.scheme == "https" else 80):
        authority += f":{port}"
    return urlunsplit((parts.scheme, authority, parts.path, "", ""))


@dataclass(frozen=True)
class Profile:
    base_url: str
    model: str
    transcription: str
    speech: str
    voice: str
    protocol: str = "chat"
    audio_format: str = "wav"

    def checked(self):
        if self.protocol not in ("chat", "responses") or self.audio_format not in ("pcm", "wav"):
            raise ValueError("Vérifiez le protocole du modèle et le format audio.")
        values = (self.model, self.transcription, self.speech, self.voice)
        if any(
            not isinstance(v, str) or not v.strip() or len(v) > 256 or not v.isprintable() for v in values
        ):
            raise ValueError("Indiquez les trois modèles et une voix.")
        return replace(self, base_url=canonical_url(self.base_url))

    @property
    def target(self):
        if self.base_url == OPENAI:
            return "Exolune/FlightComputer/OpenAI"  # existing Windows credential
        fingerprint = hashlib.sha256(self.base_url.encode()).hexdigest()
        return "Exolune/FlightComputer/Gateway/" + fingerprint

    def key(self):
        saved = vault_key(self.target)
        if saved:
            return saved
        binding = os.getenv("EXOLUNE_COMPUTER_BASE_URL")
        env_key = os.getenv("EXOLUNE_COMPUTER_API_KEY")
        if binding and env_key:
            try:
                if self.base_url == canonical_url(binding):
                    return env_key
            except ValueError:
                pass  # An invalid headless binding cannot provide a key for a saved profile.
        if self.base_url == OPENAI:
            return os.getenv("OPENAI_API_KEY")
        if self.base_url == OPENROUTER:
            return os.getenv("OPENROUTER_API_KEY")
        return None


@dataclass(frozen=True)
class RoomProfile:
    base_url: str = ""

    def checked(self):
        value = self.base_url.strip()
        parts = urlsplit(value)
        if parts.scheme in ("wss", "ws"):
            http = "https" if parts.scheme == "wss" else "http"
            normalized = canonical_url(urlunsplit(parts._replace(scheme=http)))
            if urlsplit(normalized).path:
                raise ValueError("L’adresse WebSocket du projet doit se terminer au nom du serveur.")
            return RoomProfile(parts.scheme + normalized[normalized.index(":") :])
        return RoomProfile(canonical_url(value))

    @property
    def target(self):
        return "Exolune/FlightComputer/LiveKit/" + hashlib.sha256(self.base_url.encode()).hexdigest()

    def key(self):
        saved = vault_key(self.target)
        if saved:
            return saved
        url = os.getenv("EXOLUNE_LIVEKIT_URL")
        if url and RoomProfile(url).checked() == self:
            return os.getenv("EXOLUNE_LIVEKIT_TOKEN")
        return None


def presets():
    return {
        "livekit": RoomProfile(),
        "openrouter": Profile(
            OPENROUTER,
            "mistralai/mistral-small-3.2-24b-instruct",
            "mistralai/voxtral-mini-transcribe",
            "elevenlabs/eleven-flash-v2.5",
            "sarah",
            audio_format="pcm",
        ),
        "openai": Profile(
            OPENAI,
            "gpt-4.1-mini",
            "gpt-4o-mini-transcribe",
            "gpt-4o-mini-tts",
            "coral",
            "responses",
        ),
        "custom": Profile("", "pilot", "transcription", "speech", "coral"),
    }


def configuration():
    choices = presets()
    path = data_dir() / "cloud.json"
    if path.exists():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            active = saved["active"]
            if active not in choices:
                raise ValueError
            for name, fields in saved["profiles"].items():
                profile = (RoomProfile if name == "livekit" else Profile)(**fields).checked()
                if name not in choices or (
                    name in ("openai", "openrouter") and choices[name].base_url != profile.base_url
                ):
                    raise ValueError
                choices[name] = profile
            choices[active].checked()
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise ValueError("Profil cloud illisible. Ouvrez Ctrl+K pour le corriger.") from error
        return active, choices
    if os.getenv("EXOLUNE_LIVEKIT_URL"):
        choices["livekit"] = RoomProfile(os.environ["EXOLUNE_LIVEKIT_URL"]).checked()
        return "livekit", choices
    endpoint = os.getenv("EXOLUNE_COMPUTER_BASE_URL")
    if endpoint:
        endpoint = canonical_url(endpoint)
        active = {OPENAI: "openai", OPENROUTER: "openrouter"}.get(endpoint, "custom")
        choices[active] = replace(choices[active], base_url=endpoint)
    elif os.getenv("OPENROUTER_API_KEY"):
        active = "openrouter"
    else:
        active = "openai" if choices["openai"].key() else "livekit"
    if active != "livekit" and os.getenv("EXOLUNE_COMPUTER_MODEL"):
        choices[active] = replace(choices[active], model=os.environ["EXOLUNE_COMPUTER_MODEL"])
    return active, choices


def save_profile(active, choices, profile, key):
    profile = profile.checked()
    if active not in LABELS or (
        active in ("openai", "openrouter") and profile.base_url != presets()[active].base_url
    ):
        raise ValueError("L’adresse de ce service est fixe. Sélectionnez une passerelle personnalisée.")
    choices = {**choices, active: profile}
    path = data_dir() / "cloud.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = {"active": active, "profiles": {k: asdict(p) for k, p in choices.items() if p.base_url}}
    pending = None
    try:
        with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as out:
            pending = Path(out.name)
            json.dump(saved, out, ensure_ascii=False, indent=2)
        if key.strip():
            store_key(profile.target, key.strip())
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
