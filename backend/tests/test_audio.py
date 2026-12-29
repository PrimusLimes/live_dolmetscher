import sys
import time
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from backend.audio import AudioManager
from backend.config import DEFAULT_SETTINGS


class AudioConfigTest(unittest.TestCase):
    def test_stream_and_native_modes_use_the_correct_microphone_flag(self):
        stream = AudioManager._recorder_config(DEFAULT_SETTINGS, "stream")
        native = AudioManager._recorder_config(DEFAULT_SETTINGS, "pyaudio")
        self.assertFalse(stream["use_microphone"])
        self.assertTrue(native["use_microphone"])
        self.assertIsNone(stream["input_device_index"])

    def test_compute_and_language_settings_are_forwarded(self):
        settings = dict(DEFAULT_SETTINGS)
        settings.update({"model": "tiny", "language": "de", "compute_device": "cuda"})
        config = AudioManager._recorder_config(settings, "stream")
        self.assertEqual(config["model"], "tiny")
        self.assertEqual(config["language"], "de")
        self.assertEqual(config["device"], "cuda")

    def test_shutdown_preparation_adds_missing_close_method(self):
        resource = SimpleNamespace()
        recorder = SimpleNamespace(realtime_transcription_model=resource)
        AudioManager._prepare_shutdown(recorder)
        self.assertTrue(callable(resource.close))
        resource.close()

    def test_stop_uses_shutdown_compatibility(self):
        class FakeRecorder:
            def __init__(self):
                self.realtime_transcription_model = SimpleNamespace()
                self.exited = False

            def __exit__(self, *args):
                self.exited = True
                assert callable(self.realtime_transcription_model.close)

        manager = AudioManager()
        recorder = FakeRecorder()
        manager._recorder = recorder
        manager._recorder_context = recorder
        manager.stop()
        self.assertTrue(recorder.exited)

    def test_model_change_restarts_recorder_with_callbacks(self):
        created = []

        class FakeRecorder:
            def __init__(self, **config):
                self.config = config
                self.realtime_transcription_model = SimpleNamespace()
                self.exited = False
                created.append(self)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.exited = True

            def text(self):
                time.sleep(0.01)
                return ""

        module = ModuleType("RealtimeSTT")
        module.AudioToTextRecorder = FakeRecorder
        manager = AudioManager()
        with patch.dict(sys.modules, {"RealtimeSTT": module}):
            manager.start(
                "stream",
                dict(DEFAULT_SETTINGS),
                lambda text: None,
                lambda error: None,
                on_preview=lambda text: None,
                on_recording_start=lambda: None,
            )
            first = created[-1]
            self.assertIn("on_realtime_transcription_update", first.config)
            self.assertNotIn("on_vad_detect_start", first.config)
            manager.start(
                "stream",
                {**DEFAULT_SETTINGS, "model": "tiny"},
                lambda text: None,
                lambda error: None,
            )
            self.assertTrue(first.exited)
            self.assertTrue(manager.active)
            manager.stop()
            self.assertTrue(created[-1].exited)

    def test_openrouter_uses_external_transcription_executor(self):
        created = []

        class FakeRecorder:
            def __init__(self, **config):
                self.config = config
                self.realtime_transcription_model = SimpleNamespace()
                created.append(self)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def text(self):
                return ""

        module = ModuleType("RealtimeSTT")
        module.AudioToTextRecorder = FakeRecorder
        manager = AudioManager()
        settings = dict(DEFAULT_SETTINGS)
        settings.update({
            "stt_engine": "openrouter",
            "openrouter_api_key": "key",
            "openrouter_model": "vendor/model",
        })
        executor = object()
        with (
            patch.dict(sys.modules, {"RealtimeSTT": module}),
            patch("backend.stt.create_openrouter_executor", return_value=executor),
        ):
            manager.start("stream", settings, lambda text: None, lambda error: None)
            config = created[-1].config
            self.assertIs(config["transcription_executor"], executor)
            self.assertFalse(config["enable_realtime_transcription"])
            self.assertFalse(config["enable_preview_transcription"])
            self.assertEqual(config["model"], "tiny")
            manager.stop()

    def test_status_callbacks_report_recorder_states(self):
        created = []

        class FakeRecorder:
            def __init__(self, **config):
                self.config = config
                self.realtime_transcription_model = SimpleNamespace()
                self.state = "listening"
                created.append(self)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def text(self):
                return ""

        module = ModuleType("RealtimeSTT")
        module.AudioToTextRecorder = FakeRecorder
        manager = AudioManager()
        statuses = []
        with patch.dict(sys.modules, {"RealtimeSTT": module}):
            manager.start(
                "stream",
                dict(DEFAULT_SETTINGS),
                lambda text: None,
                lambda error: None,
                on_status=statuses.append,
            )
            config = created[-1].config
            config["on_vad_detect_start"]()
            config["on_recording_start"]()
            config["on_transcription_start"](None)
            config["on_recording_stop"]()
            manager.stop()

        self.assertEqual(statuses, ["listening", "recording", "transcribing", "transcribing"])

    def test_text_loop_uses_synchronous_results(self):
        manager = AudioManager()
        received = []

        class FakeRecorder:
            def text(self):
                return "Guten Tag"

        def on_text(text):
            received.append(text)
            manager._stop.set()

        manager._recorder = FakeRecorder()
        manager._on_text = on_text
        manager._text_loop()

        self.assertEqual(received, ["Guten Tag"])

    def test_text_loop_forwards_language_to_compatible_callback(self):
        manager = AudioManager()
        received = []

        class FakeRecorder:
            detected_language = "fr"

            def text(self):
                return "Bonjour"

        def on_text(text, language=None):
            received.append((text, language))
            manager._stop.set()

        manager._recorder = FakeRecorder()
        manager._on_text = on_text
        manager._on_text_accepts_language = manager._callback_accepts_language(on_text)
        manager._text_loop()

        self.assertEqual(received, [("Bonjour", "fr")])


if __name__ == "__main__":
    unittest.main()
