import base64
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from backend.config import SettingsStore
from backend.stt import (
    OpenRouterTranscriptionExecutor,
    STTError,
    create_openrouter_executor,
    fetch_openrouter_models,
)


def response(payload, status=200):
    result = Mock()
    result.status_code = status
    result.json.return_value = payload
    result.text = json.dumps(payload)
    if status >= 400:
        result.raise_for_status.side_effect = requests.HTTPError(response=result)
    else:
        result.raise_for_status.return_value = None
    return result


class OpenRouterSTTTest(unittest.TestCase):
    @patch("backend.stt.requests.post")
    def test_executor_uploads_wav_and_returns_realtime_result(self, post):
        post.return_value = response({"text": "Guten Tag", "language": "de"})
        executor = OpenRouterTranscriptionExecutor(
            "secret",
            "vendor/custom-stt",
            base_url="https://openrouter.example/api/v1/",
            timeout=5,
        )

        result = executor.transcribe(b"\x00\x00\xff\x7f", language="de")

        self.assertEqual(result.text, "Guten Tag")
        self.assertEqual(result.info.language, "de")
        request = post.call_args
        self.assertTrue(request.args[0].endswith("/audio/transcriptions"))
        self.assertEqual(request.kwargs["headers"]["Authorization"], "Bearer secret")
        payload = request.kwargs["json"]
        self.assertEqual(payload["model"], "vendor/custom-stt")
        self.assertEqual(payload["language"], "de")
        wav_bytes = base64.b64decode(payload["input_audio"]["data"])
        self.assertEqual(payload["input_audio"]["format"], "wav")
        with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
            self.assertEqual(wav.getframerate(), 16_000)
            self.assertEqual(wav.getnchannels(), 1)
            self.assertEqual(wav.getsampwidth(), 2)
            self.assertEqual(wav.getnframes(), 2)

    @patch("backend.stt.requests.post")
    def test_manual_mode_forces_configured_language(self, post):
        post.return_value = response({"text": "Guten Tag"})
        executor = create_openrouter_executor({
            "stt_engine": "openrouter",
            "openrouter_api_key": "key",
            "openrouter_model": "vendor/model",
            "openrouter_api_url": "https://openrouter.example/api/v1",
            "language_mode": "manual",
            "language": "de",
            "source_lang": "de",
        })

        executor.transcribe(b"\x00\x00", language=None)

        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["language"], "de")
        self.assertEqual(payload["response_format"], "json")

    @patch("backend.stt.requests.post")
    def test_auto_mode_falls_back_from_verbose_to_json(self, post):
        post.side_effect = [
            response({"message": "verbose_json is not supported"}, status=400),
            response({"text": "Hello", "language": "en"}),
        ]
        executor = OpenRouterTranscriptionExecutor("key", "vendor/model")

        result = executor.transcribe(b"\x00\x00", language=None)

        self.assertEqual(result.text, "Hello")
        self.assertEqual(post.call_count, 2)
        self.assertEqual(post.call_args_list[0].kwargs["json"]["response_format"], "verbose_json")
        self.assertEqual(post.call_args_list[1].kwargs["json"]["response_format"], "json")

    def test_missing_key_and_model_are_rejected(self):
        with self.assertRaises(STTError):
            OpenRouterTranscriptionExecutor("", "vendor/model")
        with self.assertRaises(STTError):
            OpenRouterTranscriptionExecutor("key", "")

    @patch("backend.stt.requests.get")
    def test_model_catalog_is_loaded_without_exposing_key(self, get):
        get.return_value = response({"data": [{"id": "vendor/model", "name": "Custom STT"}]})
        models = fetch_openrouter_models("secret", "https://openrouter.example/api/v1")
        self.assertEqual(models, [{"id": "vendor/model", "name": "Custom STT"}])
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer secret")

    def test_factory_only_creates_executor_for_openrouter(self):
        self.assertIsNone(create_openrouter_executor({"stt_engine": "local"}))
        executor = create_openrouter_executor({
            "stt_engine": "openrouter",
            "openrouter_api_key": "key",
            "openrouter_model": "vendor/model",
            "openrouter_api_url": "https://openrouter.example/api/v1",
            "request_timeout": 10,
        })
        self.assertIsInstance(executor, OpenRouterTranscriptionExecutor)

    def test_settings_allow_arbitrary_models_and_redact_openrouter_key(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / "settings.json")
            store.update({
                "model": "vendor/local-whisper",
                "stt_engine": "openrouter",
                "openrouter_model": "vendor/remote-stt",
                "openrouter_api_key": "secret",
            })
            public = store.public()
            self.assertEqual(public["model"], "vendor/local-whisper")
            self.assertEqual(public["openrouter_model"], "vendor/remote-stt")
            self.assertTrue(public["openrouter_configured"])
            self.assertNotIn("openrouter_api_key", public)
            self.assertEqual(store.api_key("openrouter"), "secret")
            with self.assertRaises(ValueError):
                store.update({"model": ""})


if __name__ == "__main__":
    unittest.main()
