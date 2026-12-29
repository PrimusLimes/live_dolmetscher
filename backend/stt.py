"""Speech-to-text adapters used by the audio session.

OpenRouter exposes a remote STT API.  RealtimeSTT can use an external
``transcription_executor`` for final transcription, so its audio capture and VAD
handling can be reused without loading a local Whisper model.
"""

from __future__ import annotations

import base64
import io
import wave
from types import SimpleNamespace
from typing import Any

import requests


class STTError(RuntimeError):
    """A safe, user-presentable speech-to-text error."""


def _response_error(response: requests.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict):
            return str(body.get("message") or body.get("detail") or body.get("error") or body)
    except ValueError:
        pass
    return response.text[:500] or f"HTTP {response.status_code}"


def _audio_to_wav(audio: Any, sample_rate: int) -> bytes:
    """Convert RealtimeSTT's mono float audio to a PCM16 WAV payload."""

    if isinstance(audio, (bytes, bytearray, memoryview)):
        raw = bytes(audio)
        # Accept an already encoded WAV as well as raw PCM16 for tests and
        # integrations which feed audio directly to the executor.
        if raw.startswith(b"RIFF"):
            return raw
        pcm = raw
    else:
        try:
            import numpy as np
        except ImportError as exc:  # pragma: no cover - RealtimeSTT supplies numpy
            raise STTError("OpenRouter-Transkription benötigt numpy für die Audioaufbereitung") from exc

        samples = np.asarray(audio)
        if samples.size == 0:
            raise STTError("Es ist keine Audioaufzeichnung zum Transkribieren vorhanden")
        if samples.ndim > 1:
            samples = samples.mean(axis=1)
        if np.issubdtype(samples.dtype, np.integer):
            info = np.iinfo(samples.dtype)
            samples = samples.astype(np.float32) / max(abs(info.min), info.max)
        else:
            samples = samples.astype(np.float32)
        samples = np.nan_to_num(samples, nan=0.0, posinf=1.0, neginf=-1.0)
        samples = np.clip(samples, -1.0, 1.0)
        pcm = (samples * 32767).astype("<i2").tobytes()

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(int(sample_rate))
        wav.writeframes(pcm)
    return buffer.getvalue()


class OpenRouterTranscriptionExecutor:
    """RealtimeSTT-compatible executor for OpenRouter's STT endpoint."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://openrouter.ai/api/v1",
        timeout: float = 30.0,
        sample_rate: int = 16_000,
        language: str = "auto",
        language_mode: str = "auto",
    ) -> None:
        if not api_key:
            raise STTError("OpenRouter-API-Schlüssel ist nicht konfiguriert")
        if not isinstance(model, str) or not model.strip():
            raise STTError("OpenRouter-STT-Modell ist nicht konfiguriert")
        self.api_key = api_key
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = float(timeout)
        self.sample_rate = int(sample_rate)
        self.language = language
        self.language_mode = language_mode
        if self.timeout <= 0 or self.sample_rate <= 0:
            raise STTError("Timeout und Sample-Rate müssen größer als null sein")

    def transcribe(
        self,
        audio: Any,
        language: str | None = None,
        use_prompt: bool = True,
        **options: Any,
    ) -> SimpleNamespace:
        """Transcribe one RealtimeSTT audio buffer through OpenRouter."""

        del use_prompt, options  # The initial implementation uses final JSON STT only.
        wav = _audio_to_wav(audio, self.sample_rate)
        payload: dict[str, Any] = {
            "model": self.model,
            "input_audio": {
                "data": base64.b64encode(wav).decode("ascii"),
                "format": "wav",
            },
        }
        configured_language = self.language if self.language_mode == "manual" else None
        request_language = configured_language or language
        if request_language and request_language != "auto":
            payload["language"] = request_language
            payload["response_format"] = "json"
        else:
            # Automatic mode needs the detected language for direction handling.
            # Some providers do not support verbose_json; retry once with JSON.
            payload["response_format"] = "verbose_json"
        try:
            response = requests.post(
                f"{self.base_url}/audio/transcriptions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=self.timeout,
            )
            if response.status_code == 400 and payload.get("response_format") == "verbose_json":
                payload = {**payload, "response_format": "json"}
                response = requests.post(
                    f"{self.base_url}/audio/transcriptions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Accept": "application/json",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=self.timeout,
                )
            response.raise_for_status()
        except requests.RequestException as exc:
            if isinstance(exc, requests.HTTPError) and exc.response is not None:
                raise STTError(f"OpenRouter-STT-Fehler: {_response_error(exc.response)}") from exc
            raise STTError(f"OpenRouter-STT nicht erreichbar: {exc}") from exc
        try:
            result = response.json()
        except ValueError as exc:
            raise STTError("OpenRouter-STT hat eine ungültige Antwort geliefert") from exc
        if not isinstance(result, dict) or not isinstance(result.get("text"), str):
            raise STTError("OpenRouter-STT Antwort enthält keinen Text")
        detected_language = result.get("language") or request_language
        return SimpleNamespace(
            text=result["text"],
            info=SimpleNamespace(
                language=detected_language,
                language_probability=1.0 if detected_language else 0.0,
            ),
            metadata=result,
        )


def fetch_openrouter_models(
    api_key: str = "",
    base_url: str = "https://openrouter.ai/api/v1",
    timeout: float = 30.0,
) -> list[dict[str, str]]:
    """Return the public OpenRouter STT catalog without exposing the key."""

    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        response = requests.get(
            f"{base_url.rstrip('/')}/audio/transcriptions/models",
            headers=headers,
            timeout=float(timeout),
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        if isinstance(exc, requests.HTTPError) and exc.response is not None:
            raise STTError(f"OpenRouter-Modellliste nicht erreichbar: {_response_error(exc.response)}") from exc
        raise STTError(f"OpenRouter-Modellliste nicht erreichbar: {exc}") from exc
    try:
        payload = response.json()
    except ValueError as exc:
        raise STTError("OpenRouter-Modellliste hat eine ungültige Antwort geliefert") from exc
    items = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise STTError("OpenRouter-Modellliste enthält keine Modellliste")
    models: list[dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            continue
        models.append({"id": item["id"], "name": str(item.get("name") or item["id"])})
    return models


def create_openrouter_executor(settings: dict[str, Any]) -> OpenRouterTranscriptionExecutor | None:
    """Create the executor only when OpenRouter STT is selected."""

    if settings.get("stt_engine", "local") != "openrouter":
        return None
    return OpenRouterTranscriptionExecutor(
        api_key=settings.get("openrouter_api_key", ""),
        model=settings.get("openrouter_model", ""),
        base_url=settings.get("openrouter_api_url", "https://openrouter.ai/api/v1"),
        timeout=float(settings.get("request_timeout", 30.0)),
        language=settings.get("language", "auto"),
        language_mode=settings.get("language_mode", "auto"),
    )
