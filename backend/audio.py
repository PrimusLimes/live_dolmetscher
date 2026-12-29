"""Optional RealtimeSTT audio sessions.

The module deliberately imports RealtimeSTT only when a session is started so
that settings and cloud translation remain usable without audio dependencies.
"""

from __future__ import annotations

import inspect
import logging
import subprocess
import threading
from typing import Any, Callable


# The optional second argument carries the STT-detected language.  Keeping the
# callback flexible preserves compatibility with existing one-argument clients.
TextCallback = Callable[..., None]
ErrorCallback = Callable[[str], None]
PreviewCallback = Callable[[str], None]
RecordingCallback = Callable[[], None]
StatusCallback = Callable[[str], None]

logger = logging.getLogger(__name__)


class AudioManager:
    """Own one recorder and its optional arecord subprocess.

    A single session is intentional: the application is a live interpreter,
    not a multi-user audio server.  WebSocket clients can connect to receive
    events while this manager owns the actual recorder.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._recorder: Any = None
        self._recorder_context: Any = None
        self._text_thread: threading.Thread | None = None
        self._audio_thread: threading.Thread | None = None
        self._arecord: subprocess.Popen[bytes] | None = None
        self._on_text: TextCallback | None = None
        self._on_text_accepts_language = False
        self._on_error: ErrorCallback | None = None
        self._on_preview: PreviewCallback | None = None
        self._on_recording_start: RecordingCallback | None = None
        self._on_recording_stop: RecordingCallback | None = None
        self._on_status: StatusCallback | None = None
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    @property
    def recorder_state(self) -> str:
        if not self._active or self._recorder is None:
            return "stopped"
        return str(getattr(self._recorder, "state", "unknown"))

    @staticmethod
    def _recorder_config(settings: dict[str, Any], audio_input: str) -> dict[str, Any]:
        language = settings.get("language", "auto")
        if settings.get("language_mode") == "manual":
            language = settings.get("source_lang", language)
        return {
            "model": settings.get("model", "small"),
            "language": None if language == "auto" else language,
            "device": settings.get("compute_device", "cpu"),
            "compute_type": settings.get("compute_type", "int8"),
            "input_device_index": settings.get("audio_device")
            if audio_input == "pyaudio"
            else None,
            "use_microphone": audio_input == "pyaudio",
            "silero_sensitivity": 0.4,
            "post_speech_silence_duration": float(settings.get("silence_duration", 0.3)),
            "min_length_of_recording": 0.2,
            "min_gap_between_recordings": 0.15,
            "enable_realtime_transcription": bool(settings.get("live_preview", False)),
            "debug_mode": False,
            "use_extended_logging": False,
            "print_transcription_time": False,
        }

    @staticmethod
    def _callback_accepts_language(callback: TextCallback) -> bool:
        """Return whether a callback can receive text and detected language."""

        try:
            parameters = list(inspect.signature(callback).parameters.values())
        except (TypeError, ValueError):
            return False
        positional = [
            parameter for parameter in parameters
            if parameter.kind in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            )
        ]
        return len(positional) >= 2 or any(
            parameter.kind == inspect.Parameter.VAR_POSITIONAL for parameter in parameters
        )

    def start(
        self,
        audio_input: str,
        settings: dict[str, Any],
        on_text: TextCallback,
        on_error: ErrorCallback,
        on_preview: PreviewCallback | None = None,
        on_recording_start: RecordingCallback | None = None,
        on_recording_stop: RecordingCallback | None = None,
        on_status: StatusCallback | None = None,
    ) -> None:
        with self._lock:
            if self._active:
                self.stop()
            self._stop.clear()
            self._on_text = on_text
            self._on_text_accepts_language = self._callback_accepts_language(on_text)
            self._on_error = on_error
            self._on_preview = on_preview
            self._on_recording_start = on_recording_start
            self._on_recording_stop = on_recording_stop
            self._on_status = on_status
            try:
                from RealtimeSTT import AudioToTextRecorder
            except ImportError as exc:
                raise RuntimeError(
                    "RealtimeSTT ist nicht installiert: "
                    'python -m pip install "RealtimeSTT[faster-whisper]"'
                ) from exc
            try:
                recorder_config = self._recorder_config(settings, audio_input)
                stt_engine = settings.get("stt_engine", "local")
                if stt_engine == "openrouter":
                    from .stt import create_openrouter_executor

                    executor = create_openrouter_executor(settings)
                    if executor is None:  # defensive: the setting was just checked
                        raise RuntimeError("OpenRouter-STT-Executor konnte nicht erstellt werden")
                    recorder_config["transcription_executor"] = executor
                    # OpenRouter provides final transcription only in this
                    # integration.  Do not initialize a local realtime model.
                    recorder_config["enable_realtime_transcription"] = False
                    recorder_config["enable_preview_transcription"] = False
                    recorder_config["model"] = "tiny"  # metadata only; no local model is loaded
                    recorder_config["device"] = "cpu"
                elif stt_engine != "local":
                    raise RuntimeError(f"Unbekannte Transkriptions-Engine: {stt_engine}")
                def recording_started() -> None:
                    if on_recording_start is not None:
                        on_recording_start()
                    if on_status is not None:
                        on_status("recording")

                def recording_stopped() -> None:
                    if on_recording_stop is not None:
                        on_recording_stop()
                    if on_status is not None:
                        on_status("transcribing")

                def transcription_started(_audio: Any) -> None:
                    if on_status is not None:
                        on_status("transcribing")

                def listening() -> None:
                    if on_status is not None:
                        on_status("listening")

                if on_preview is not None:
                    recorder_config["on_realtime_transcription_update"] = on_preview
                if on_recording_start is not None or on_status is not None:
                    recorder_config["on_recording_start"] = recording_started
                if on_recording_stop is not None or on_status is not None:
                    recorder_config["on_recording_stop"] = recording_stopped
                if on_status is not None:
                    # These callbacks report recorder state only; they do not
                    # define recording boundaries for latency measurements.
                    recorder_config["on_vad_detect_start"] = listening
                    recorder_config["on_transcription_start"] = transcription_started
                self._recorder = AudioToTextRecorder(**recorder_config)
                self._recorder_context = self._recorder.__enter__()
                if audio_input == "alsa":
                    self._start_arecord(settings)
                self._active = True
                self._text_thread = threading.Thread(
                    target=self._text_loop,
                    name="realtime-transcription",
                    daemon=True,
                )
                self._text_thread.start()
            except Exception:
                self.stop()
                raise

    def _start_arecord(self, settings: dict[str, Any]) -> None:
        device = settings.get("alsa_device", "pulse")
        command = [
            "arecord", "-q", "-D", str(device),
            "-t", "raw", "-f", "S16_LE", "-r", "16000", "-c", "1",
        ]
        try:
            self._arecord = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=None,
                bufsize=0,
            )
        except FileNotFoundError as exc:
            raise RuntimeError("arecord fehlt: sudo pacman -S alsa-utils") from exc
        assert self._arecord.stdout is not None
        self._audio_thread = threading.Thread(
            target=self._feed_arecord,
            args=(self._arecord.stdout,),
            name="arecord-feed",
            daemon=True,
        )
        self._audio_thread.start()

    def _feed_arecord(self, stream: Any) -> None:
        try:
            while not self._stop.is_set():
                chunk = stream.read(3200)  # 100 ms at 16 kHz, S16_LE, mono
                if not chunk:
                    if not self._stop.is_set():
                        self._report_error("arecord hat den Audiostream beendet")
                    break
                if self._recorder is not None:
                    self._recorder.feed_audio(chunk, original_sample_rate=16000)
        except Exception as exc:
            if not self._stop.is_set():
                self._report_error(f"Audiofehler: {type(exc).__name__}: {exc}")

    def _text_loop(self) -> None:
        try:
            while not self._stop.is_set():
                recorder = self._recorder
                if recorder is None:
                    break
                # RealtimeSTT's text(callback) starts a new thread and returns
                # immediately in current releases.  Calling it in a loop would
                # therefore create overlapping transcription requests.  Use the
                # synchronous return value instead and handle one result at a time.
                text = recorder.text()
                if recorder is not self._recorder or self._stop.is_set():
                    break
                callback = self._on_text
                if callback is not None:
                    # Empty results are forwarded too: the application uses them
                    # to consume the corresponding queued recording start.
                    detected_language = getattr(recorder, "detected_language", None) if text else None
                    if detected_language and self._on_text_accepts_language:
                        callback(text or "", detected_language)
                    else:
                        # Older one-argument callbacks remain supported when no
                        # language metadata is available.
                        callback(text or "")
                if not text:
                    # Avoid a busy loop if a recorder returns immediately without
                    # audio while a session is being stopped.
                    self._stop.wait(0.01)
        except Exception as exc:
            if not self._stop.is_set():
                self._report_error(f"Transkriptionsfehler: {type(exc).__name__}: {exc}")

    def _report_error(self, message: str) -> None:
        callback = self._on_error
        if callback is not None:
            callback(message)

    def feed_audio(self, chunk: bytes) -> None:
        """Feed a PCM16 mono 16 kHz chunk from a web/mobile client."""

        if not self._active or self._recorder is None:
            raise RuntimeError("Keine Audiostream-Sitzung aktiv")
        self._recorder.feed_audio(chunk, original_sample_rate=16000)

    @staticmethod
    def _prepare_shutdown(recorder: Any) -> None:
        """Work around RealtimeSTT engines that lack a close() method.

        RealtimeSTT 1.2's shutdown helper unconditionally calls close() on
        realtime model resources. Some FasterWhisper engine versions do not
        expose it. A no-op is safe here because there is no close operation to
        perform; removing the reference is a fallback for slotted objects.
        """

        for attribute in (
            "realtime_transcription_model",
            "ultrafast_realtime_transcription_model",
            "preview_transcription_model",
        ):
            resource = getattr(recorder, attribute, None)
            if resource is None or callable(getattr(resource, "close", None)):
                continue
            try:
                setattr(resource, "close", lambda: None)
            except Exception:
                try:
                    setattr(recorder, attribute, None)
                except Exception:
                    logger.debug("Could not prepare %s for shutdown", attribute)

    def stop(self) -> None:
        with self._lock:
            self._stop.set()
            self._active = False
            recorder = self._recorder
            context = self._recorder_context
            arecord = self._arecord
            self._recorder = None
            self._recorder_context = None
            self._arecord = None
            if arecord is not None:
                try:
                    arecord.terminate()
                    arecord.wait(timeout=2)
                except Exception:
                    try:
                        arecord.kill()
                    except Exception:
                        pass
            if context is not None and recorder is not None:
                try:
                    self._prepare_shutdown(recorder)
                    recorder.__exit__(None, None, None)
                except Exception as exc:
                    logger.warning("RealtimeSTT shutdown failed: %s", exc)
            current = threading.current_thread()
            for thread in (self._text_thread, self._audio_thread):
                if thread is not None and thread is not current:
                    thread.join(timeout=2)
            self._text_thread = None
            self._audio_thread = None
            self._on_text = None
            self._on_text_accepts_language = False
            self._on_error = None
            self._on_preview = None
            self._on_recording_start = None
            self._on_recording_stop = None
            self._on_status = None
