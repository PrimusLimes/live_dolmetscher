import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.config import SettingsStore
from backend.service import ApplicationState, SegmentProcessor, state


class FakeTranslator:
    def translate(self, text, source_lang, target_lang):
        return f"{source_lang}->{target_lang}: {text}"


class SegmentProcessingTest(unittest.TestCase):
    def test_segment_is_translated_and_logged_without_changing_global_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "session.txt"
            store = SettingsStore(Path(directory) / "settings.json")
            store.update({"translation_engine": "argos", "log_path": str(log_path)})
            with (
                patch.object(state, "settings", store),
                patch.object(state, "translator_for", return_value=FakeTranslator()),
            ):
                event = state.process_segment("Guten Tag")
            self.assertEqual(event["source_lang"], "de")
            self.assertEqual(event["target_lang"], "fr")
            self.assertIn("de->fr", event["translation"])
            self.assertIn("Guten Tag", log_path.read_text(encoding="utf-8"))

    def test_empty_segment_is_rejected(self):
        with self.assertRaises(ValueError):
            state.process_segment("  ")

    def test_queue_uses_injected_segment_processor(self):
        finished = threading.Event()
        events = []

        def process(text, **kwargs):
            return {"type": "transcription", "text": text}

        def callback(event):
            events.append(event)
            finished.set()

        processor = SegmentProcessor(callback, process)
        try:
            processor.submit("Guten Tag")
            self.assertTrue(finished.wait(2), "Segment was not processed")
        finally:
            processor.close()
        self.assertEqual(events, [{"type": "transcription", "text": "Guten Tag"}])


class FakeSegmentProcessor:
    def __init__(self):
        self.segments = []

    def submit(self, segment):
        self.segments.append(segment)


class RecordingClockTest(unittest.TestCase):
    def make_state(self):
        app_state = ApplicationState()
        app_state.processor.close()
        app_state.processor = FakeSegmentProcessor()
        return app_state

    def test_recording_stop_preserves_start_until_transcription(self):
        app_state = self.make_state()
        app_state.handle_recording_start()
        app_state.handle_recording_stop()

        self.assertEqual(len(app_state._recording_starts), 1)
        app_state.handle_transcription_text("Guten Tag")

        segment = app_state.processor.segments[0]
        self.assertIsNotNone(segment.recording_started_at)
        self.assertIsNotNone(segment.transcription_completed_at)
        self.assertEqual(len(app_state._recording_starts), 0)

    def test_overlapping_recordings_keep_their_own_start_times(self):
        app_state = self.make_state()
        with patch("backend.service.time.perf_counter", side_effect=[100.0, 200.0, 300.0, 400.0]):
            app_state.handle_recording_start()
            app_state.handle_recording_start()
            app_state.handle_transcription_text("first")
            app_state.handle_transcription_text("second")

        first, second = app_state.processor.segments
        self.assertEqual(first.recording_started_at, 100.0)
        self.assertEqual(second.recording_started_at, 200.0)
        self.assertEqual(first.transcription_completed_at, 300.0)
        self.assertEqual(second.transcription_completed_at, 400.0)

    def test_reset_recording_clock_discards_pending_starts(self):
        app_state = self.make_state()
        app_state.handle_recording_start()
        app_state.reset_recording_clock()
        app_state.handle_transcription_text("Guten Tag")

        self.assertIsNone(app_state.processor.segments[0].recording_started_at)
        self.assertEqual(len(app_state._recording_starts), 0)

    def test_empty_transcription_consumes_its_recording_start(self):
        app_state = self.make_state()
        app_state.handle_recording_start()
        app_state.handle_transcription_text("")
        app_state.handle_recording_start()
        app_state.handle_transcription_text("Guten Tag")

        self.assertIsNotNone(app_state.processor.segments[0].recording_started_at)
        self.assertIsNotNone(app_state.processor.segments[1].recording_started_at)
        self.assertEqual(len(app_state._recording_starts), 0)


class LanguageDirectionTest(unittest.TestCase):
    def make_state(self, directory, **values):
        store = SettingsStore(Path(directory) / "settings.json")
        store.update({"translation_engine": "none", "log_path": str(Path(directory) / "session.txt"), **values})
        app_state = ApplicationState()
        app_state.processor.close()
        app_state.processor = FakeSegmentProcessor()
        app_state.settings = store
        app_state._last_source_lang = None
        return app_state, store

    def test_auto_mode_alternates_target_and_updates_runtime_direction(self):
        with tempfile.TemporaryDirectory() as directory:
            app_state, store = self.make_state(directory, target_lang="fr")
            with (
                patch.object(app_state, "translator_for", return_value=FakeTranslator()),
                patch("backend.service.append_log"),
            ):
                first = app_state.process_segment("Guten Tag", detected_language="de")
                second = app_state.process_segment("Bonjour", detected_language="fr")
                self.assertEqual(store.get()["target_lang"], "de")
                third = app_state.process_segment("Guten Tag", detected_language="de")

            self.assertEqual((first["source_lang"], first["target_lang"]), ("de", "fr"))
            self.assertEqual((second["source_lang"], second["target_lang"]), ("fr", "de"))
            self.assertEqual((third["source_lang"], third["target_lang"]), ("de", "fr"))

    def test_manual_mode_uses_fixed_pair_and_can_be_swapped(self):
        with tempfile.TemporaryDirectory() as directory:
            app_state, store = self.make_state(
                directory,
                language_mode="manual",
                language="de",
                source_lang="de",
                target_lang="fr",
            )
            with (
                patch.object(app_state, "translator_for", return_value=FakeTranslator()),
                patch("backend.service.append_log"),
            ):
                first = app_state.process_segment("Guten Tag", detected_language="fr")
                store.update(
                    {"language": "fr", "source_lang": "fr", "target_lang": "de"},
                    persist=False,
                )
                second = app_state.process_segment("Bonjour")

            self.assertEqual((first["source_lang"], first["target_lang"]), ("de", "fr"))
            self.assertEqual((second["source_lang"], second["target_lang"]), ("fr", "de"))

    def test_segment_keeps_direction_when_toggle_happens_before_processing(self):
        with tempfile.TemporaryDirectory() as directory:
            app_state, store = self.make_state(
                directory,
                language_mode="manual",
                language="de",
                source_lang="de",
                target_lang="fr",
            )
            app_state.handle_transcription_text("Guten Tag", "de")
            segment = app_state.processor.segments[0]
            store.update(
                {"language": "fr", "source_lang": "fr", "target_lang": "de"},
                persist=False,
            )
            with (
                patch.object(app_state, "translator_for", return_value=FakeTranslator()),
                patch("backend.service.append_log"),
            ):
                event = app_state.process_segment(
                    segment.text,
                    detected_language=segment.detected_language,
                    language_mode=segment.language_mode,
                    source_lang=segment.source_lang,
                    target_lang=segment.target_lang,
                )
            self.assertEqual((event["source_lang"], event["target_lang"]), ("de", "fr"))

    def test_arbitrary_language_code_is_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            app_state, _ = self.make_state(directory, target_lang="en")
            with (
                patch.object(app_state, "translator_for", return_value=FakeTranslator()),
                patch("backend.service.append_log"),
            ):
                event = app_state.process_segment("Hello", detected_language="en")
            self.assertEqual(event["source_lang"], "en")
            self.assertNotEqual(event["target_lang"], "en")


if __name__ == "__main__":
    unittest.main()
