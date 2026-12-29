import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.config import SettingsStore
from backend.database import MeasurementStore
from backend.service import state


class FakeTranslator:
    def translate(self, text, source_lang, target_lang):
        return "Bonjour"


class MeasurementStoreTest(unittest.TestCase):
    def test_save_and_list_measurements(self):
        with tempfile.TemporaryDirectory() as directory:
            store = MeasurementStore(Path(directory) / "measurements.db")
            event = {
                "timestamp": "2026-01-01T00:00:00",
                "text": "Guten Tag",
                "translation": "Bonjour",
                "source_lang": "de",
                "target_lang": "fr",
                "timing": {
                    "recording_start": "2026-01-01T00:00:00",
                    "transcription": "2026-01-01T00:00:01",
                    "translation_end": "2026-01-01T00:00:02",
                    "transcription_duration_ms": 1000.0,
                    "translation_duration_ms": 1000.0,
                    "total_duration_ms": 2000.0,
                },
            }
            settings = {
                "model": "small",
                "compute_device": "cpu",
                "compute_type": "int8",
                "language": "auto",
                "silence_duration": 0.3,
                "translation_engine": "argos",
                "test_mode": True,
            }
            store.save(event, settings)
            rows = store.list()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["text"], "Guten Tag")
            self.assertEqual(rows[0]["transcription_duration_ms"], 1000.0)
            self.assertEqual(rows[0]["settings"]["model"], "small")
            self.assertNotIn("settings_json", rows[0])

    def test_test_mode_process_segment_saves_timing_and_redacts_secrets(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = SettingsStore(Path(directory) / "settings.json")
            settings.update({
                "translation_engine": "argos",
                "test_mode": True,
                "log_path": str(Path(directory) / "session.txt"),
                "deepl_api_key": "secret",
            })
            measurements = MeasurementStore(Path(directory) / "measurements.db")
            with (
                patch.object(state, "settings", settings),
                patch.object(state, "translator_for", return_value=FakeTranslator()),
                patch.object(state, "_measurement_store", measurements),
            ):
                event = state.process_segment(
                    "Guten Tag",
                    recording_started_at=time.perf_counter() - 0.05,
                    recording_started_iso="2026-01-01T00:00:00",
                )
            self.assertIn("timing", event)
            self.assertIsNotNone(event["timing"]["transcription_duration_ms"])
            self.assertIsNotNone(event["timing"]["total_duration_ms"])
            rows = measurements.list()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["text"], "Guten Tag")
            self.assertNotIn("secret", str(rows[0]["settings"]))

    def test_filters_and_clear(self):
        with tempfile.TemporaryDirectory() as directory:
            store = MeasurementStore(Path(directory) / "measurements.db")
            base_event = {
                "source_lang": "de",
                "target_lang": "fr",
                "timing": {
                    "recording_start": "2026-01-01T00:00:00",
                    "transcription": "2026-01-01T00:00:01",
                    "translation_end": "2026-01-01T00:00:02",
                    "transcription_duration_ms": 500.0,
                    "translation_duration_ms": 250.0,
                    "total_duration_ms": 750.0,
                },
            }
            settings_template = {
                "compute_device": "cpu",
                "compute_type": "int8",
                "language": "auto",
                "silence_duration": 0.3,
            }
            entries = [
                ("2026-01-01T10:00:00", "argos", "small", "alpha", 900.0),
                ("2026-01-02T10:00:00", "deepl", "medium", "beta", 1200.0),
            ]
            for timestamp, engine, model, text, total in entries:
                event = dict(base_event)
                event.update({"timestamp": timestamp, "text": text, "translation": text.upper()})
                event["timing"] = dict(base_event["timing"], total_duration_ms=total)
                settings = dict(settings_template, model=model, translation_engine=engine)
                store.save(event, settings)

            filtered = store.list(filters={"engine": "argos"})
            self.assertEqual(len(filtered), 1)
            self.assertEqual(filtered[0]["translation_engine"], "argos")

            date_filtered = store.list(filters={"since": "2026-01-02T00:00:00"})
            self.assertEqual(len(date_filtered), 1)
            self.assertEqual(date_filtered[0]["text"], "beta")

            query_filtered = store.list(filters={"text_query": "alp"})
            self.assertEqual(len(query_filtered), 1)
            self.assertEqual(query_filtered[0]["text"], "alpha")

            short_total = store.list(filters={"max_total_ms": 950})
            self.assertEqual(len(short_total), 1)
            self.assertEqual(short_total[0]["text"], "alpha")

            cleared = store.clear()
            self.assertGreaterEqual(cleared, 2)
            self.assertEqual(store.list(), [])

    def test_models_are_unique_and_include_stt_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            store = MeasurementStore(Path(directory) / "measurements.db")
            event = {
                "text": "Test",
                "translation": "",
                "source_lang": "de",
                "target_lang": "fr",
                "timing": {},
            }
            for model, engine in (
                ("small", "local"),
                ("small", "local"),
                ("vendor/remote", "openrouter"),
            ):
                store.save(event, {
                    "model": model,
                    "openrouter_model": model,
                    "stt_engine": engine,
                    "translation_engine": "none",
                })

            self.assertEqual(store.models(), [
                {"model": "small", "stt_engine": "local"},
                {"model": "vendor/remote", "stt_engine": "openrouter"},
            ])


if __name__ == "__main__":
    unittest.main()
