import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.config import SettingsStore, detect_language


class SettingsStoreTest(unittest.TestCase):
    def test_defaults_and_secrets_are_redacted(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            store.update({"translation_engine": "deepl", "deepl_api_key": "secret"})
            public = store.public()
            self.assertNotIn("deepl_api_key", public)
            self.assertTrue(public["deepl_configured"])
            self.assertEqual(store.api_key("deepl"), "secret")
            saved = json.loads(store.path.read_text(encoding="utf-8"))
            self.assertEqual(saved["deepl_api_key"], "secret")

    def test_empty_password_keeps_existing_key_and_read_only_fields_are_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            store.update({"deepl_api_key": "secret", "deepl_configured": False})
            store.update({"deepl_api_key": "", "silence_duration": "0.5"})
            self.assertEqual(store.api_key("deepl"), "secret")
            self.assertEqual(store.get()["silence_duration"], 0.5)

    def test_environment_key_is_used_without_settings_file(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"DEEPL_API_KEY": "from-env"}):
                store = SettingsStore(Path(directory) / "missing.json")
                self.assertEqual(store.api_key("deepl"), "from-env")

    def test_language_heuristic(self):
        self.assertEqual(detect_language("Bonjour, comment allez vous ?"), "fr")
        self.assertEqual(detect_language("Guten Tag, willkommen"), "de")

    def test_language_pair_sync_and_runtime_update_does_not_persist(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            store.update({
                "language_mode": "manual",
                "language": "de",
                "source_lang": "de",
                "target_lang": "fr",
            })
            self.assertEqual(store.get()["language"], store.get()["source_lang"])
            before = store.path.read_text(encoding="utf-8")
            store.update({"source_lang": "fr", "target_lang": "de"}, persist=False)
            self.assertEqual(store.get()["language"], "fr")
            self.assertEqual(store.get()["source_lang"], "fr")
            self.assertEqual(store.get()["target_lang"], "de")
            self.assertEqual(store.path.read_text(encoding="utf-8"), before)
            store.update({"language_mode": "auto"})
            self.assertEqual(store.get()["language"], "auto")
            self.assertEqual(store.get()["source_lang"], "auto")

    def test_legacy_identical_language_pair_is_migrated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(json.dumps({
                "language": "de",
                "source_lang": "de",
                "target_lang": "de",
            }), encoding="utf-8")
            store = SettingsStore(path)
            self.assertEqual(store.get()["language_mode"], "manual")
            self.assertEqual(store.get()["source_lang"], "de")
            self.assertEqual(store.get()["target_lang"], "fr")

    def test_unsupported_saved_language_is_migrated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(json.dumps({
                "language_mode": "manual",
                "language": "ar",
                "source_lang": "ar",
                "target_lang": "ar",
            }), encoding="utf-8")
            store = SettingsStore(path)
            self.assertEqual(store.get()["source_lang"], "de")
            self.assertEqual(store.get()["target_lang"], "fr")

    def test_arbitrary_language_pair_is_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            store.update({
                "language_mode": "manual",
                "language": "nl",
                "source_lang": "nl",
                "target_lang": "de",
            })
            self.assertEqual(store.get()["source_lang"], "nl")
            self.assertEqual(store.get()["target_lang"], "de")


if __name__ == "__main__":
    unittest.main()
