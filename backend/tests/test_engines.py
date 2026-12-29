import unittest
from unittest.mock import Mock, patch

import requests

from backend.engines import (
    DeepLTranslator,
    OpusMTTranslator,
    SupertextTranslator,
    TranslationError,
    create_translator,
)


def response(payload, status=200):
    result = Mock()
    result.status_code = status
    result.json.return_value = payload
    result.text = str(payload)
    if status >= 400:
        result.raise_for_status.side_effect = requests.HTTPError(response=result)
    else:
        result.raise_for_status.return_value = None
    return result


class EngineTest(unittest.TestCase):
    @patch("backend.engines.requests.post")
    def test_deepl_request_and_response(self, post):
        post.return_value = response({"translations": [{"text": "Bonjour"}]})
        translator = DeepLTranslator("key", "https://api-free.deepl.com/v2/translate")
        self.assertEqual(translator.translate("Guten Tag", "de", "fr"), "Bonjour")
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["target_lang"], "FR")
        self.assertEqual(payload["source_lang"], "DE")
        self.assertEqual(
            post.call_args.kwargs["headers"]["Authorization"],
            "DeepL-Auth-Key key",
        )

    @patch("backend.engines.requests.post")
    def test_supertext_uses_ai_text_endpoint_and_regional_target(self, post):
        post.return_value = response({"translated_text": ["Hallo"]})
        translator = SupertextTranslator("key", "https://api.supertext.com/v1")
        self.assertEqual(translator.translate("Bonjour", "auto", "de"), "Hallo")
        self.assertTrue(post.call_args.args[0].endswith("/translate/ai/text"))
        self.assertEqual(post.call_args.kwargs["json"]["target_lang"], "de-DE")
        self.assertNotIn("source_lang", post.call_args.kwargs["json"])

    @patch("backend.engines.requests.post")
    def test_api_errors_are_safe_translation_errors(self, post):
        post.return_value = response({"message": "invalid key"}, status=403)
        translator = DeepLTranslator("bad", "https://example.invalid")
        with self.assertRaises(TranslationError):
            translator.translate("Hallo", "de", "fr")

    def test_factory_none_and_opus_model_pairs(self):
        self.assertIsNone(create_translator({"translation_engine": "none"}))
        self.assertEqual(
            set(OpusMTTranslator.MODEL_URLS),
            {("de", "fr"), ("fr", "de")},
        )


if __name__ == "__main__":
    unittest.main()
