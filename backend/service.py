"""FastAPI service used by Quasar, Electron and the Docker web deployment."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from fastapi import Body, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .audio import AudioManager
from .config import (
    TARGET_LANGUAGES,
    SettingsStore,
    detect_language,
    normalize_language,
)
from .database import MeasurementStore
from .engines import TranslationError, Translator, create_translator
from .stt import STTError, fetch_openrouter_models


logger = logging.getLogger(__name__)


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1)
    source_lang: str | None = None
    target_lang: str | None = None


@dataclass(frozen=True)
class SegmentInput:
    text: str
    recording_started_at: float | None = None
    recording_started_iso: str | None = None
    transcription_completed_at: float | None = None
    transcription_completed_iso: str | None = None
    detected_language: str | None = None
    language_mode: str | None = None
    source_lang: str | None = None
    target_lang: str | None = None


class SegmentProcessor:
    """Serialize segments so live translations retain their spoken order."""

    def __init__(
        self,
        callback: Callable[[dict[str, Any]], None],
        segment_processor: Callable[..., dict[str, Any]],
    ) -> None:
        self.callback = callback
        self.segment_processor = segment_processor
        self._queue: queue.Queue[SegmentInput | None] = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="translation-queue", daemon=True)
        self._thread.start()

    def submit(self, segment: SegmentInput | str) -> None:
        if isinstance(segment, str):
            segment = SegmentInput(segment)
        if segment.text and segment.text.strip():
            self._queue.put(segment)

    def _run(self) -> None:
        while True:
            segment = self._queue.get()
            try:
                if segment is None:
                    return
                kwargs: dict[str, Any] = {
                    "recording_started_at": segment.recording_started_at,
                    "recording_started_iso": segment.recording_started_iso,
                    "transcription_completed_at": segment.transcription_completed_at,
                    "transcription_completed_iso": segment.transcription_completed_iso,
                }
                for key in ("detected_language", "language_mode", "source_lang", "target_lang"):
                    value = getattr(segment, key)
                    if value is not None:
                        kwargs[key] = value
                event = self.segment_processor(segment.text, **kwargs)
                self.callback(event)
            except Exception as exc:  # keep the worker alive for the next segment
                logger.exception("Segment processing failed")
                self.callback({"type": "error", "message": str(exc)})
            finally:
                self._queue.task_done()

    def close(self) -> None:
        self._queue.put(None)
        self._thread.join(timeout=2)


class ApplicationState:
    def __init__(self) -> None:
        self.settings = SettingsStore()
        self.audio = AudioManager()
        self.clients: set[asyncio.Queue[dict[str, Any]]] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self._translators: dict[tuple[Any, ...], Translator] = {}
        self._translator_lock = threading.RLock()
        self._timing_lock = threading.Lock()
        self._language_lock = threading.Lock()
        self._last_source_lang: str | None = None
        # RealtimeSTT can start the next recording while the previous final
        # transcription is still running.  Keep one start timestamp per recording
        # and consume them in FIFO order when final text arrives.
        self._recording_starts: deque[tuple[float, str]] = deque()
        self._measurement_store: MeasurementStore | None = None
        self.processor = SegmentProcessor(self.publish, self.process_segment)

    def _take_recording_start(self) -> tuple[float | None, str | None]:
        with self._timing_lock:
            if not self._recording_starts:
                return None, None
            return self._recording_starts.popleft()

    def reset_recording_clock(self) -> None:
        """Discard pending starts when an audio session is explicitly stopped."""

        with self._timing_lock:
            self._recording_starts.clear()

    def _get_measurement_store(self) -> MeasurementStore:
        if self._measurement_store is None:
            self._measurement_store = MeasurementStore()
        return self._measurement_store

    def publish(self, event: dict[str, Any]) -> None:
        """Thread-safe publish from recorder/translation worker threads."""

        if self.loop is None:
            return
        for client in tuple(self.clients):
            self.loop.call_soon_threadsafe(client.put_nowait, event)

    def translator_for(self, settings: dict[str, Any]) -> Translator | None:
        engine = settings["translation_engine"]
        # The key contains secrets only in memory; it is never logged or sent
        # to the frontend.  Including them ensures a changed key takes effect.
        key = (
            engine,
            settings.get("compute_device"),
            settings.get("compute_type"),
            settings.get("deepl_api_url"),
            settings.get("supertext_api_url"),
            settings.get("deepl_api_key"),
            settings.get("supertext_api_key"),
            settings.get("request_timeout"),
        )
        with self._translator_lock:
            if key not in self._translators:
                self._translators[key] = create_translator(settings)
            return self._translators[key]

    def handle_recording_start(self) -> None:
        with self._timing_lock:
            self._recording_starts.append(
                (time.perf_counter(), datetime.now().isoformat(timespec="milliseconds"))
            )

    def handle_recording_stop(self) -> None:
        # The final transcription is produced after this callback.  The start
        # timestamp must remain queued until handle_transcription_text consumes it.
        self.publish({"type": "preview", "text": ""})

    def handle_preview(self, text: str) -> None:
        cleaned = (text or "").strip()
        self.publish({"type": "preview", "text": cleaned})

    def handle_transcription_text(self, text: str, detected_language: str | None = None) -> None:
        # Capture the end of the STT result before it can wait in the translation
        # queue.  Empty results also consume a queued recording start so that the
        # next non-empty result is matched to the correct recording.
        transcription_completed_at = time.perf_counter()
        transcription_completed_iso = datetime.now().isoformat(timespec="milliseconds")
        started_at, started_iso = self._take_recording_start()
        settings = self.settings.get()
        self.processor.submit(
            SegmentInput(
                text,
                recording_started_at=started_at,
                recording_started_iso=started_iso,
                transcription_completed_at=transcription_completed_at,
                transcription_completed_iso=transcription_completed_iso,
                detected_language=detected_language,
                language_mode=settings.get("language_mode", "auto"),
                source_lang=settings.get("source_lang", "auto"),
                target_lang=settings.get("target_lang", "fr"),
            )
        )

    @staticmethod
    def _fallback_target(source: str) -> str:
        """Choose a different target when no previous source is available."""

        for candidate in ("de", "fr", "en"):
            if candidate in TARGET_LANGUAGES and candidate != source:
                return candidate
        return next(code for code in sorted(TARGET_LANGUAGES) if code != source)

    def process_segment(
        self,
        text: str,
        overrides: dict[str, Any] | None = None,
        recording_started_at: float | None = None,
        recording_started_iso: str | None = None,
        transcription_completed_at: float | None = None,
        transcription_completed_iso: str | None = None,
        detected_language: str | None = None,
        language_mode: str | None = None,
        source_lang: str | None = None,
        target_lang: str | None = None,
    ) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise ValueError("Leerer Text")
        transcription_perf = (
            transcription_completed_at
            if transcription_completed_at is not None
            else time.perf_counter()
        )
        transcription_iso = transcription_completed_iso or datetime.now().isoformat(timespec="milliseconds")
        settings = self.settings.get()
        if overrides:
            # Request-level language overrides are useful for manual translation
            # and do not persist user preferences.
            settings.update(overrides)
        engine = settings["translation_engine"]
        mode = language_mode or settings.get("language_mode", "auto")
        if overrides and "language_mode" in overrides:
            mode = overrides["language_mode"]
        if mode not in {"auto", "manual"}:
            raise ValueError("Ungültiger Sprachmodus")
        configured_source = (
            source_lang if source_lang is not None else settings.get("source_lang", "auto")
        )
        if overrides and "source_lang" in overrides:
            configured_source = overrides["source_lang"]
        raw_override = overrides.get("source_lang") if overrides else None
        override_source = normalize_language(raw_override) if raw_override else None
        if raw_override and not override_source:
            raise ValueError("Ungültige Quellsprache")
        detected = normalize_language(detected_language)
        if not detected or detected == "auto":
            detected = detect_language(text)
        if override_source and override_source != "auto":
            source = override_source
        elif mode == "manual":
            source = normalize_language(configured_source)
        else:
            source = detected
        if not source or source == "auto" or source not in TARGET_LANGUAGES:
            raise ValueError(
                "Sprache konnte nicht automatisch erkannt werden; bitte manuell setzen"
            )
        target_setting = (
            target_lang if target_lang is not None else settings.get("target_lang", "fr")
        )
        if overrides and "target_lang" in overrides:
            target_setting = overrides["target_lang"]
        target = normalize_language(target_setting)
        if target not in TARGET_LANGUAGES:
            raise ValueError("Ungültige Zielsprache")

        target_changed = False
        with self._language_lock:
            previous_source = self._last_source_lang
            if source == target:
                if mode == "auto" and previous_source and previous_source != source:
                    # Conversation direction alternates when the detected source
                    # is already the configured target language.
                    target = previous_source
                elif mode == "auto":
                    target = self._fallback_target(source)
                else:
                    raise ValueError("Quell- und Zielsprache müssen unterschiedlich sein")
                target_changed = target != settings.get("target_lang")

        # Use the known source explicitly for every adapter.  This is important
        # for automatic mode as well as for manually selected language pairs.
        engine_source = source
        translation_started = time.perf_counter()
        translator = self.translator_for(settings)
        translation = ""
        if translator is not None:
            translation = translator.translate(text, engine_source, target)
        translation_ended = time.perf_counter()
        if (
            target_changed
            and not (overrides and "target_lang" in overrides)
            and self.settings.get()["target_lang"] == settings.get("target_lang")
        ):
            # Keep the new direction for subsequent segments without writing it
            # to the user's saved settings file.  A newer direction change makes
            # this update stale and is therefore left untouched.
            self.settings.update({"target_lang": target}, persist=False)
        with self._language_lock:
            self._last_source_lang = source
        translation_duration_ms = (translation_ended - translation_started) * 1000
        event = {
            "type": "transcription",
            "text": text,
            "translation": translation,
            "source_lang": source,
            "target_lang": target,
            "engine": engine,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
        if settings.get("test_mode"):
            timing = {
                "recording_start": recording_started_iso,
                "transcription": transcription_iso,
                "translation_end": datetime.now().isoformat(timespec="milliseconds"),
                "transcription_duration_ms": (
                    (transcription_perf - recording_started_at) * 1000
                    if recording_started_at is not None
                    else None
                ),
                "translation_duration_ms": translation_duration_ms,
                "total_duration_ms": (
                    (translation_ended - recording_started_at) * 1000
                    if recording_started_at is not None
                    else None
                ),
            }
            event["timing"] = timing
            public_settings = self.settings.public()
            if overrides:
                public_settings.update(overrides)
            try:
                self._get_measurement_store().save(event, public_settings)
            except Exception as exc:
                logger.exception("Could not save test measurement")
                event["warning"] = "Testdaten konnten nicht gespeichert werden"
            logger.info(
                "Test measurement: transcription=%s ms, translation=%s ms, total=%s ms",
                timing["transcription_duration_ms"],
                timing["translation_duration_ms"],
                timing["total_duration_ms"],
            )
        try:
            append_log(Path(settings.get("log_path", "protokoll.txt")), event)
        except OSError as exc:
            logger.warning("Could not write session log: %s", exc)
            event["warning"] = "Protokoll konnte nicht geschrieben werden"
        return event

    def close(self) -> None:
        self.audio.stop()
        self.reset_recording_clock()
        self.processor.close()
        with self._translator_lock:
            self._translators.clear()


def append_log(path: Path, event: dict[str, Any]) -> None:
    """Append the same UTF-8 transcript format as the original scripts."""

    path = path.expanduser()
    if path.parent != Path(""):
        path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    source = event["source_lang"].upper()
    target = event["target_lang"].upper()
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{timestamp}] {source}: {event['text']}\n")
        if event.get("translation"):
            handle.write(f"[{timestamp}] {target}: {event['translation']}\n")
        handle.write("\n")


state = ApplicationState()
app = FastAPI(title="Live Dolmetscher", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup() -> None:
    state.loop = asyncio.get_running_loop()


@app.on_event("shutdown")
async def shutdown() -> None:
    await asyncio.to_thread(state.close)


@app.get("/api/health")
@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "realtime_stt_available": importlib.util.find_spec("RealtimeSTT") is not None,
        "audio_active": state.audio.active,
        "audio_state": state.audio.recorder_state,
    }


@app.get("/api/settings")
async def get_settings() -> dict[str, Any]:
    return state.settings.public()


@app.put("/api/settings")
async def put_settings(values: dict[str, Any] = Body(...)) -> dict[str, Any]:
    try:
        return state.settings.update(values)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _normalize_iso(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Ungültiger Zeitpunkt für {field}") from exc
    return parsed.isoformat(timespec="milliseconds")


@app.get("/api/openrouter/models")
async def openrouter_models() -> dict[str, Any]:
    """List OpenRouter STT models without returning the configured API key."""

    try:
        settings = state.settings.get()
        models = await asyncio.to_thread(
            fetch_openrouter_models,
            state.settings.api_key("openrouter"),
            settings.get("openrouter_api_url", "https://openrouter.ai/api/v1"),
            float(settings.get("request_timeout", 30.0)),
        )
        return {"models": models}
    except STTError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Could not list OpenRouter STT models")
        raise HTTPException(status_code=500, detail="OpenRouter-Modelle konnten nicht geladen werden") from exc


@app.get("/api/test-measurements/models")
async def test_measurement_models() -> dict[str, Any]:
    """Return only models present in the stored test measurements."""

    try:
        return {"models": await asyncio.to_thread(state._get_measurement_store().models)}
    except Exception as exc:
        logger.exception("Could not read test measurement models")
        raise HTTPException(status_code=500, detail="Modelle konnten nicht geladen werden") from exc


@app.get("/api/test-measurements")
async def test_measurements(
    limit: int = Query(100, ge=1, le=1000),
    engine: str | None = Query(None, description="Filter nach Übersetzungs-Engine"),
    model: str | None = Query(None, description="Filter nach Transkriptions-Modell"),
    compute_device: str | None = Query(None, description="Filter nach Compute-Device"),
    compute_type: str | None = Query(None, description="Filter nach Compute-Type"),
    search: str | None = Query(None, description="Text- oder Übersetzungs-Substring"),
    date_from: str | None = Query(None, description="ISO-Startzeit (inklusive)"),
    date_to: str | None = Query(None, description="ISO-Endzeit (inklusive)"),
    max_total_ms: float | None = Query(None, ge=0, description="Maximale Gesamtzeit"),
) -> dict[str, Any]:
    filters = {
        "engine": engine,
        "model": model,
        "compute_device": compute_device,
        "compute_type": compute_type,
        "text_query": search,
        "since": _normalize_iso(date_from, "date_from"),
        "until": _normalize_iso(date_to, "date_to"),
        "max_total_ms": max_total_ms,
    }
    try:
        return {
            "measurements": await asyncio.to_thread(
                state._get_measurement_store().list,
                limit,
                filters,
            )
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Could not read test measurements")
        raise HTTPException(status_code=500, detail="Testmessungen konnten nicht geladen werden") from exc


@app.delete("/api/test-measurements")
async def delete_test_measurements() -> dict[str, Any]:
    try:
        deleted = await asyncio.to_thread(state._get_measurement_store().clear)
        return {"deleted": deleted}
    except Exception as exc:
        logger.exception("Could not clear test measurements")
        raise HTTPException(status_code=500, detail="Testmessungen konnten nicht gelöscht werden") from exc


@app.post("/api/translate")
async def translate(request: TranslateRequest) -> dict[str, Any]:
    overrides: dict[str, Any] = {}
    if request.source_lang is not None:
        overrides["source_lang"] = request.source_lang
    if request.target_lang is not None:
        overrides["target_lang"] = request.target_lang
    try:
        return await asyncio.to_thread(state.process_segment, request.text, overrides)
    except (TranslationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Translation failed")
        raise HTTPException(status_code=500, detail="Übersetzung fehlgeschlagen") from exc


@app.get("/api/devices")
async def devices() -> dict[str, Any]:
    try:
        import pyaudio
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="PyAudio ist nicht installiert") from exc

    def list_devices() -> list[dict[str, Any]]:
        audio = pyaudio.PyAudio()
        try:
            result = []
            for index in range(audio.get_device_count()):
                info = audio.get_device_info_by_index(index)
                if int(info.get("maxInputChannels", 0)) > 0:
                    result.append({
                        "index": index,
                        "name": info["name"],
                        "sample_rate": int(info.get("defaultSampleRate", 16000)),
                    })
            return result
        finally:
            audio.terminate()

    try:
        return {"devices": await asyncio.to_thread(list_devices)}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Audiogeräte nicht lesbar: {exc}") from exc


async def websocket_sender(websocket: WebSocket, events: asyncio.Queue[dict[str, Any]]) -> None:
    try:
        while True:
            event = await events.get()
            await websocket.send_json(event)
    except (WebSocketDisconnect, RuntimeError):
        return


@app.websocket("/ws/audio")
async def audio_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    events: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
    state.clients.add(events)
    sender = asyncio.create_task(websocket_sender(websocket, events))
    await events.put({"type": "status", "status": state.audio.recorder_state})
    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if "bytes" in message and message["bytes"] is not None:
                try:
                    await asyncio.to_thread(state.audio.feed_audio, message["bytes"])
                except Exception as exc:
                    await events.put({"type": "error", "message": str(exc)})
                continue
            data = message.get("text")
            if not data:
                continue
            try:
                control = json.loads(data)
            except json.JSONDecodeError:
                await events.put({"type": "error", "message": "Ungültige WebSocket-Nachricht"})
                continue
            kind = control.get("type")
            if kind == "start":
                try:
                    # A start control can restart an existing recorder.  Pending
                    # starts from the old session must not be matched to new text.
                    state.reset_recording_clock()
                    if control.get("settings"):
                        state.settings.update(
                            control["settings"],
                            persist=control.get("persist_settings", True),
                        )
                    settings = state.settings.get()
                    audio_input = control.get("audio", settings["audio_input"])
                    if audio_input == "native":
                        audio_input = settings["audio_input"]
                    if audio_input not in {"stream", "pyaudio", "alsa"}:
                        raise ValueError("Unbekannter Audiomodus")
                    await asyncio.to_thread(
                        state.audio.start,
                        audio_input,
                        settings,
                        state.handle_transcription_text,
                        lambda message: state.publish({"type": "error", "message": message}),
                        on_preview=state.handle_preview,
                        on_recording_start=state.handle_recording_start,
                        on_recording_stop=state.handle_recording_stop,
                        on_status=lambda status: state.publish({"type": "status", "status": status}),
                    )
                    await events.put({"type": "status", "status": "running", "audio": audio_input})
                except Exception as exc:
                    await events.put({"type": "error", "message": str(exc)})
            elif kind == "stop":
                await asyncio.to_thread(state.audio.stop)
                state.reset_recording_clock()
                await events.put({"type": "status", "status": "stopped"})
            elif kind == "settings":
                try:
                    values = control.get("settings")
                    if not isinstance(values, dict):
                        raise ValueError("Spracheinstellungen müssen ein JSON-Objekt sein")
                    allowed = {"language_mode", "language", "source_lang", "target_lang"}
                    values = {key: value for key, value in values.items() if key in allowed}
                    if not values:
                        raise ValueError("Keine Sprachänderungen übergeben")
                    # Direction changes in the conversation are runtime-only and
                    # must not overwrite the saved user preferences.
                    state.settings.update(values, persist=False)
                    await events.put({"type": "status", "status": "settings_updated"})
                except (ValueError, TypeError) as exc:
                    await events.put({"type": "error", "message": str(exc)})
            elif kind == "translate":
                try:
                    event = await asyncio.to_thread(state.process_segment, control.get("text", ""))
                    await events.put(event)
                except Exception as exc:
                    await events.put({"type": "error", "message": str(exc)})
            elif kind == "ping":
                await events.put({"type": "status", "status": "idle"})
    except WebSocketDisconnect:
        pass
    finally:
        state.clients.discard(events)
        sender.cancel()
        # A disconnected client must not leave a microphone or arecord running.
        await asyncio.to_thread(state.audio.stop)


# Allow `python -m backend.service` as a convenient development entrypoint.
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.service:app", host="0.0.0.0", port=8000, reload=False)
