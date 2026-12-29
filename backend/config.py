"""Application settings and language helpers.

Settings are stored outside the repository by default.  API keys are never
included in the public representation returned to the Quasar frontend.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from pathlib import Path
from typing import Any


DEFAULT_SETTINGS: dict[str, Any] = {
    "audio_input": "stream",
    "audio_device": None,
    "alsa_device": "pulse",
    "stt_engine": "local",
    "model": "small",
    "openrouter_api_url": "https://openrouter.ai/api/v1",
    "openrouter_model": "openai/whisper-1",
    "compute_device": "cpu",
    "compute_type": "int8",
    "language": "auto",
    "language_mode": "auto",
    "silence_duration": 0.3,
    "live_preview": False,
    "test_mode": False,
    "translation_engine": "argos",
    "source_lang": "auto",
    "target_lang": "fr",
    "log_path": os.environ.get("LIVE_DOLMETSCHER_LOG_PATH", "protokoll.txt"),
    "deepl_api_url": "https://api-free.deepl.com/v2/translate",
    "supertext_api_url": "https://api.supertext.com/v1",
    "request_timeout": 30.0,
}

# Model names are deliberately not restricted to a fixed list.  RealtimeSTT
# accepts additional Whisper models and model paths; OpenRouter STT model IDs
# are supplied separately through ``openrouter_model``.
AUDIO_INPUTS = {"stream", "pyaudio", "alsa"}
STT_ENGINES = {"local", "openrouter"}
COMPUTE_DEVICES = {"cpu", "cuda"}
COMPUTE_TYPES = {"int8", "float16", "float32"}
# Initial selection: the intersection of the Qwen3-ASR main-language template
# and the languages supported by the Supertext API. Chinese dialects and other
# languages outside that intersection are intentionally excluded.
LANGUAGE_CODES = {
    "zh", "en", "de", "fr", "es", "pt", "id", "it", "ko", "ru",
    "th", "vi", "ja", "tr", "nl", "sv", "da", "fi", "pl", "cs",
    "el", "hu", "ro",
}
LANGUAGES = {"auto"} | LANGUAGE_CODES
TARGET_LANGUAGES = LANGUAGE_CODES
LANGUAGE_MODES = {"auto", "manual"}
LANGUAGE_ALIASES = {
    "chinese": "zh", "english": "en", "cantonese": "yue", "arabic": "ar",
    "german": "de", "french": "fr", "spanish": "es", "portuguese": "pt",
    "indonesian": "id", "italian": "it", "korean": "ko", "russian": "ru",
    "thai": "th", "vietnamese": "vi", "japanese": "ja", "turkish": "tr",
    "hindi": "hi", "malay": "ms", "dutch": "nl", "swedish": "sv",
    "danish": "da", "finnish": "fi", "polish": "pl", "czech": "cs",
    "filipino": "fil", "persian": "fa", "greek": "el", "hungarian": "hu",
    "macedonian": "mk", "romanian": "ro",
}
TRANSLATION_ENGINES = {"none", "argos", "opus-mt", "deepl", "supertext"}
API_KEY_FIELDS = {"deepl_api_key", "supertext_api_key", "openrouter_api_key"}
SETTING_FIELDS = set(DEFAULT_SETTINGS) | API_KEY_FIELDS

FRENCH_KEYWORDS = {
    "le", "la", "les", "un", "une", "des", "de", "à", "et", "est", "en",
    "je", "tu", "il", "elle", "nous", "vous", "ils", "elles", "bonjour",
    "merci", "au", "du", "ce", "cette", "qui", "que", "pour", "dans", "sur",
    "par", "avec", "pas", "plus", "mais", "comme", "si", "quand", "où", "quoi",
}


def normalize_language(language: str | None) -> str | None:
    """Normalize ISO codes and the language names used by Qwen3-ASR."""

    if language is None:
        return None
    value = str(language).strip().lower()
    if not value:
        return None
    if value == "auto":
        return "auto"
    if value in LANGUAGE_ALIASES:
        return LANGUAGE_ALIASES[value]
    return value if value in TARGET_LANGUAGES else None


GERMAN_KEYWORDS = {
    "guten", "tag", "willkommen", "hallo", "wie", "geht", "ihnen", "und",
    "der", "die", "das", "ein", "eine", "ich", "du", "nicht", "bitte", "danke",
}


def detect_language(text: str) -> str | None:
    """Small DE/FR fallback used only when STT supplied no language metadata."""

    words = re.findall(r"[^\W\d_]+", text.lower(), flags=re.UNICODE)
    french_count = sum(word in FRENCH_KEYWORDS for word in words)
    german_count = sum(word in GERMAN_KEYWORDS for word in words)
    if french_count >= 2 and french_count >= german_count:
        return "fr"
    if german_count:
        return "de"
    return None


def opposite_language(language: str) -> str:
    return "de" if language == "fr" else "fr"


def _config_path() -> Path:
    configured = os.environ.get("LIVE_DOLMETSCHER_CONFIG")
    if configured:
        return Path(configured).expanduser()
    config_dir = os.environ.get("LIVE_DOLMETSCHER_CONFIG_DIR")
    if config_dir:
        return Path(config_dir).expanduser() / "settings.json"
    return Path.home() / ".config" / "live-dolmetscher" / "settings.json"


class SettingsStore:
    """Thread-safe JSON settings store with secret redaction."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else _config_path()
        self._lock = threading.RLock()
        self._settings = dict(DEFAULT_SETTINGS)
        self._api_keys = {key: "" for key in API_KEY_FIELDS}
        self._load()

    def _load(self) -> None:
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                # A damaged local settings file should not prevent the service
                # from starting.  The next explicit save will replace it.
                data = {}
            if isinstance(data, dict):
                for key in DEFAULT_SETTINGS:
                    if key in data:
                        self._settings[key] = data[key]
                for key in API_KEY_FIELDS:
                    value = data.get(key, "")
                    if isinstance(value, str):
                        self._api_keys[key] = value
                # Settings written before language_mode existed used a concrete
                # STT/source language.  Preserve them as a manual language pair.
                if "language_mode" not in data and (
                    self._settings.get("language") != "auto"
                    or self._settings.get("source_lang") != "auto"
                ):
                    self._settings["language_mode"] = "manual"
        self._settings = self._normalize(self._settings)
        if self._settings.get("language_mode") == "manual":
            source = self._settings.get("source_lang")
            language = self._settings.get("language")
            if source not in TARGET_LANGUAGES:
                source = language if language in TARGET_LANGUAGES else "de"
            self._settings["source_lang"] = source
            self._settings["language"] = source
            target = self._settings.get("target_lang")
            if target not in TARGET_LANGUAGES or target == source:
                # Older configurations could contain identical or no longer
                # supported languages.  Migrate them instead of refusing to start.
                self._settings["target_lang"] = "fr" if source != "fr" else "de"
        self._validate(self._settings)
        # Environment variables are useful for Docker and systemd deployments,
        # including when no settings file exists yet.
        env_keys = {
            "deepl_api_key": os.environ.get("DEEPL_API_KEY"),
            "supertext_api_key": os.environ.get("SUPERTEXT_API_KEY"),
            "openrouter_api_key": os.environ.get("OPENROUTER_API_KEY"),
        }
        for key, value in env_keys.items():
            if value:
                self._api_keys[key] = value

    @staticmethod
    def _normalize(
        settings: dict[str, Any], updated_keys: set[str] | None = None
    ) -> dict[str, Any]:
        result = dict(settings)
        try:
            result["audio_device"] = (
                int(result["audio_device"]) if result["audio_device"] is not None else None
            )
            result["silence_duration"] = float(result["silence_duration"])
            result["request_timeout"] = float(result["request_timeout"])
        except (TypeError, ValueError) as exc:
            raise ValueError("Numerische Einstellungen sind ungültig") from exc
        for key in ("model", "openrouter_model", "openrouter_api_url"):
            if isinstance(result.get(key), str):
                result[key] = result[key].strip()
        for key in ("live_preview", "test_mode"):
            if isinstance(result[key], str):
                result[key] = result[key].lower() in {"1", "true", "yes", "on"}
            else:
                result[key] = bool(result[key])

        # Transkriptions- und Übersetzungs-Quellsprache sind ein gemeinsamer
        # Wert.  Auto mode always uses automatic detection on both sides.
        mode = result.get("language_mode", "auto")
        if mode == "auto":
            result["language"] = "auto"
            result["source_lang"] = "auto"
        elif mode == "manual":
            updated = updated_keys or set()
            if "language" in updated and "source_lang" not in updated:
                selected = result.get("language")
            elif "source_lang" in updated and "language" not in updated:
                selected = result.get("source_lang")
            elif updated:
                # The settings UI edits source_lang; keep that value canonical
                # when a client sends both fields.
                selected = result.get("source_lang")
            else:
                # Migration of older settings: prefer a concrete STT language,
                # then fall back to the translation source language.
                selected = (
                    result.get("language")
                    if result.get("language") != "auto"
                    else result.get("source_lang")
                )
            result["language"] = selected
            result["source_lang"] = selected
        return result

    @staticmethod
    def _validate(settings: dict[str, Any]) -> None:
        if settings["audio_input"] not in AUDIO_INPUTS:
            raise ValueError("Ungültiger Audioeingang")
        if settings["stt_engine"] not in STT_ENGINES:
            raise ValueError("Ungültige Transkriptions-Engine")
        if not isinstance(settings["model"], str) or not settings["model"].strip():
            raise ValueError("Lokales STT-Modell oder Modellpfad ist erforderlich")
        if not isinstance(settings["openrouter_model"], str) or not settings["openrouter_model"].strip():
            raise ValueError("OpenRouter-STT-Modell ist erforderlich")
        if not isinstance(settings["openrouter_api_url"], str) or not settings["openrouter_api_url"].strip():
            raise ValueError("OpenRouter-API-URL ist erforderlich")
        if settings["compute_device"] not in COMPUTE_DEVICES:
            raise ValueError("Ungültiges Compute-Device")
        if settings["compute_type"] not in COMPUTE_TYPES:
            raise ValueError("Ungültiger Compute-Type")
        mode = settings.get("language_mode", "auto")
        if mode not in LANGUAGE_MODES:
            raise ValueError("Ungültiger Sprachmodus")
        if settings["language"] not in LANGUAGES:
            raise ValueError("Ungültige Transkriptionssprache")
        if settings["source_lang"] not in LANGUAGES:
            raise ValueError("Ungültige Quellsprache")
        if settings["target_lang"] not in TARGET_LANGUAGES:
            raise ValueError("Ungültige Zielsprache")
        if mode == "auto":
            if settings["language"] != "auto" or settings["source_lang"] != "auto":
                raise ValueError("Automatischer Modus benötigt automatische Spracherkennung")
        else:
            if settings["language"] != settings["source_lang"]:
                raise ValueError("Transkriptions- und Quellsprache müssen identisch sein")
            if settings["source_lang"] == "auto":
                raise ValueError("Manueller Modus benötigt eine konkrete Quellsprache")
            if settings["source_lang"] == settings["target_lang"]:
                raise ValueError("Quell- und Zielsprache müssen unterschiedlich sein")
        if settings["translation_engine"] not in TRANSLATION_ENGINES:
            raise ValueError("Ungültige Übersetzungsengine")
        if not isinstance(settings["audio_device"], (int, type(None))):
            raise ValueError("Audio Gerät muss eine Zahl oder null sein")
        if float(settings["silence_duration"]) <= 0:
            raise ValueError("Pausendauer muss größer als null sein")
        if float(settings["request_timeout"]) <= 0:
            raise ValueError("Timeout muss größer als null sein")

    def _save_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = dict(self._settings)
        data.update(self._api_keys)
        # Atomic replacement prevents a interrupted write from leaving a
        # partially readable JSON document.
        fd, temporary = tempfile.mkstemp(prefix="settings-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def get(self) -> dict[str, Any]:
        with self._lock:
            result = dict(self._settings)
            result.update(self._api_keys)
            return result

    def public(self) -> dict[str, Any]:
        with self._lock:
            result = dict(self._settings)
            result["deepl_configured"] = bool(self._api_keys["deepl_api_key"])
            result["supertext_configured"] = bool(self._api_keys["supertext_api_key"])
            result["openrouter_configured"] = bool(self._api_keys["openrouter_api_key"])
            return result

    def api_key(self, engine: str) -> str:
        with self._lock:
            if engine == "deepl":
                return self._api_keys["deepl_api_key"]
            if engine == "supertext":
                return self._api_keys["supertext_api_key"]
            if engine == "openrouter":
                return self._api_keys["openrouter_api_key"]
            return ""

    def update(self, values: dict[str, Any], persist: bool = True) -> dict[str, Any]:
        if not isinstance(values, dict):
            raise ValueError("Einstellungen müssen ein JSON-Objekt sein")
        read_only = {"deepl_configured", "supertext_configured", "openrouter_configured"}
        unknown = set(values) - SETTING_FIELDS - read_only
        if unknown:
            raise ValueError(f"Unbekannte Einstellungen: {', '.join(sorted(unknown))}")
        with self._lock:
            candidate = dict(self._settings)
            candidate_keys = dict(self._api_keys)
            for key, value in values.items():
                if key in API_KEY_FIELDS:
                    # Empty password fields mean "keep the existing key".
                    if isinstance(value, str) and value:
                        candidate_keys[key] = value
                    continue
                if key in read_only:
                    continue
                candidate[key] = value
            candidate = self._normalize(candidate, set(values))
            self._validate(candidate)
            self._settings = candidate
            self._api_keys = candidate_keys
            if persist:
                self._save_locked()
            return self.public()
