"""Translation engine adapters.

Heavy dependencies are imported lazily.  This keeps the HTTP service and the
settings page usable on machines where only the cloud APIs are installed.
"""

from __future__ import annotations

import os
import subprocess
import threading
import zipfile
from pathlib import Path
from typing import Any, Protocol

import requests


class TranslationError(RuntimeError):
    """A safe, user-presentable translation error."""


class Translator(Protocol):
    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        """Translate one segment between the two supported languages."""


def _require_key(key: str, name: str) -> str:
    if not key:
        raise TranslationError(f"{name}-API-Schlüssel ist nicht konfiguriert")
    return key


def _response_error(response: requests.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict):
            return str(body.get("message") or body.get("detail") or body.get("error") or body)
    except ValueError:
        pass
    return response.text[:500] or f"HTTP {response.status_code}"


class ArgosTranslator:
    """Argos Translate with explicit DE↔EN↔FR pivoting.

    The original application needs two inference passes for DE→FR.  The
    adapter keeps that behavior as a fallback, while using a direct package if
    one happens to be installed in a newer Argos installation.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._atr: Any = None
        self._apkg: Any = None

    def _load(self) -> None:
        if self._atr is not None:
            return
        try:
            import argostranslate.package as apkg
            import argostranslate.translate as atr
        except ImportError as exc:
            raise TranslationError(
                "Argos Translate ist nicht installiert: python -m pip install argostranslate"
            ) from exc
        self._apkg = apkg
        self._atr = atr

    def _installed_pairs(self) -> set[tuple[str, str]]:
        self._load()
        return {
            (package.from_code, package.to_code)
            for package in self._apkg.get_installed_packages()
        }

    def _ensure_package(self, source: str, target: str) -> None:
        self._load()
        if (source, target) in self._installed_pairs():
            return
        self._apkg.update_package_index()
        available = self._apkg.get_available_packages()
        package = next(
            (item for item in available if (item.from_code, item.to_code) == (source, target)),
            None,
        )
        if package is None:
            raise TranslationError(f"Argos-Paket {source}→{target} ist nicht verfügbar")
        if hasattr(package, "install"):
            package.install()
        else:
            self._apkg.install_from_path(package.download())

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        if source_lang == target_lang:
            return text
        with self._lock:
            self._load()
            installed = self._installed_pairs()
            if (source_lang, target_lang) in installed:
                return self._atr.translate(text, source_lang, target_lang)
            if source_lang == "de" and target_lang == "fr":
                pivot = ("de", "en", "fr")
            elif source_lang == "fr" and target_lang == "de":
                pivot = ("fr", "en", "de")
            else:
                raise TranslationError("Argos unterstützt hier nur DE↔FR")
            first, middle, last = pivot
            self._ensure_package(first, middle)
            self._ensure_package(middle, last)
            intermediate = self._atr.translate(text, first, middle)
            return self._atr.translate(intermediate, middle, last)


class OpusMTTranslator:
    """Direct OPUS-MT models executed by CTranslate2 and SentencePiece.

    Model archives are downloaded once into a user/model-cache directory and
    converted once with CTranslate2's OPUS-MT converter.  No PyTorch runtime is
    required by this adapter.
    """

    MODEL_URLS = {
        ("de", "fr"): "https://object.pouta.csc.fi/OPUS-MT-models/de-fr/opus-2020-01-08.zip",
        ("fr", "de"): "https://object.pouta.csc.fi/OPUS-MT-models/fr-de/opus-2020-01-09.zip",
    }

    def __init__(self, device: str = "cpu", compute_type: str = "int8") -> None:
        self.device = device
        self.compute_type = compute_type
        self.cache_dir = Path(
            os.environ.get(
                "LIVE_DOLMETSCHER_MODEL_CACHE",
                str(Path.home() / ".cache" / "live-dolmetscher" / "opus-mt"),
            )
        ).expanduser()
        self._lock = threading.RLock()
        self._models: dict[tuple[str, str], tuple[Any, Any, Any]] = {}

    def _download_and_extract(self, pair: tuple[str, str]) -> Path:
        model_dir = self.cache_dir / f"{pair[0]}-{pair[1]}"
        model_dir.mkdir(parents=True, exist_ok=True)
        if (model_dir / "source.spm").exists():
            return model_dir
        url = self.MODEL_URLS[pair]
        archive = model_dir / "model.zip"
        try:
            with requests.get(url, stream=True, timeout=120) as response:
                response.raise_for_status()
                with archive.open("wb") as handle:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            handle.write(chunk)
            with zipfile.ZipFile(archive) as zipped:
                for member in zipped.infolist():
                    destination = (model_dir / member.filename).resolve()
                    if model_dir.resolve() not in destination.parents:
                        raise TranslationError("Unsicherer Pfad im OPUS-MT-Archiv")
                    zipped.extract(member, model_dir)
        except (requests.RequestException, OSError, zipfile.BadZipFile) as exc:
            raise TranslationError(f"OPUS-MT-Modell konnte nicht geladen werden: {exc}") from exc
        finally:
            archive.unlink(missing_ok=True)
        if not (model_dir / "source.spm").exists():
            raise TranslationError("OPUS-MT-Archiv enthält kein source.spm")
        return model_dir

    def _get_model(self, source: str, target: str) -> tuple[Any, Any, Any]:
        pair = (source, target)
        with self._lock:
            if pair in self._models:
                return self._models[pair]
            try:
                import ctranslate2
                import sentencepiece as spm
            except ImportError as exc:
                raise TranslationError(
                    "OPUS-MT benötigt ctranslate2 und sentencepiece: "
                    "python -m pip install ctranslate2 sentencepiece"
                ) from exc
            model_dir = self._download_and_extract(pair)
            converted_dir = model_dir / "ct2"
            if not converted_dir.exists():
                try:
                    subprocess.run(
                        [
                            "ct2-opus-mt-converter",
                            "--model_dir",
                            str(model_dir),
                            "--output_dir",
                            str(converted_dir),
                        ],
                        check=True,
                        capture_output=True,
                        text=True,
                        timeout=300,
                    )
                except (OSError, subprocess.SubprocessError) as exc:
                    raise TranslationError(f"OPUS-MT-Konvertierung fehlgeschlagen: {exc}") from exc
            source_sp = spm.SentencePieceProcessor()
            source_sp.Load(str(model_dir / "source.spm"))
            target_sp_path = model_dir / "target.spm"
            target_sp = source_sp
            if target_sp_path.exists():
                target_sp = spm.SentencePieceProcessor()
                target_sp.Load(str(target_sp_path))
            translator = ctranslate2.Translator(
                str(converted_dir), device=self.device, compute_type=self.compute_type
            )
            self._models[pair] = (translator, source_sp, target_sp)
            return self._models[pair]

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        if source_lang == target_lang:
            return text
        if (source_lang, target_lang) not in self.MODEL_URLS:
            raise TranslationError("OPUS-MT unterstützt hier nur DE↔FR")
        translator, source_sp, target_sp = self._get_model(source_lang, target_lang)
        tokens = source_sp.EncodeAsPieces(text)
        result = translator.translate_batch([tokens], beam_size=1)
        hypothesis = result[0].hypotheses[0]
        return target_sp.DecodePieces(hypothesis)


class DeepLTranslator:
    def __init__(self, api_key: str, base_url: str, timeout: float = 30.0) -> None:
        self.api_key = _require_key(api_key, "DeepL")
        self.base_url = base_url
        self.timeout = timeout

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        if source_lang == target_lang:
            return text
        payload: dict[str, Any] = {"text": [text], "target_lang": target_lang.upper()}
        if source_lang != "auto":
            payload["source_lang"] = source_lang.upper()
        try:
            response = requests.post(
                self.base_url,
                headers={"Authorization": f"DeepL-Auth-Key {self.api_key}"},
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            return response.json()["translations"][0]["text"]
        except requests.RequestException as exc:
            if isinstance(exc, requests.HTTPError) and exc.response is not None:
                detail = _response_error(exc.response)
                raise TranslationError(f"DeepL-Fehler: {detail}") from exc
            raise TranslationError(f"DeepL nicht erreichbar: {exc}") from exc
        except (ValueError, KeyError, IndexError) as exc:
            raise TranslationError("DeepL hat eine ungültige Antwort geliefert") from exc


class SupertextTranslator:
    """Supertext v1 AI text adapter (not the delayed human-review endpoint)."""

    def __init__(self, api_key: str, base_url: str, timeout: float = 30.0) -> None:
        self.api_key = _require_key(api_key, "Supertext")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    @staticmethod
    def _target_code(language: str) -> str:
        # Supertext v1 requires regional target codes for German and French.
        return {"de": "de-DE", "fr": "fr-FR"}.get(language, language)

    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        if source_lang == target_lang:
            return text
        payload: dict[str, Any] = {
            "text": [text],
            "target_lang": self._target_code(target_lang),
        }
        if source_lang != "auto":
            payload["source_lang"] = source_lang
        try:
            response = requests.post(
                f"{self.base_url}/translate/ai/text",
                headers={
                    "Authorization": f"Supertext-Auth-Key {self.api_key}",
                    "Accept": "application/json",
                },
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            result = response.json()
            return result["translated_text"][0]
        except requests.RequestException as exc:
            if isinstance(exc, requests.HTTPError) and exc.response is not None:
                detail = _response_error(exc.response)
                raise TranslationError(f"Supertext-Fehler: {detail}") from exc
            raise TranslationError(f"Supertext nicht erreichbar: {exc}") from exc
        except (ValueError, KeyError, IndexError) as exc:
            raise TranslationError("Supertext hat eine ungültige Antwort geliefert") from exc


def create_translator(settings: dict[str, Any]) -> Translator | None:
    """Create the selected translator from a settings dictionary."""

    engine = settings.get("translation_engine", "none")
    timeout = float(settings.get("request_timeout", 30.0))
    if engine == "none":
        return None
    if engine == "argos":
        return ArgosTranslator()
    if engine == "opus-mt":
        return OpusMTTranslator(
            device=settings.get("compute_device", "cpu"),
            compute_type=settings.get("compute_type", "int8"),
        )
    if engine == "deepl":
        return DeepLTranslator(
            settings.get("deepl_api_key", ""),
            settings.get("deepl_api_url", "https://api-free.deepl.com/v2/translate"),
            timeout,
        )
    if engine == "supertext":
        return SupertextTranslator(
            settings.get("supertext_api_key", ""),
            settings.get("supertext_api_url", "https://api.supertext.com/v1"),
            timeout,
        )
    raise TranslationError(f"Unbekannte Übersetzungsengine: {engine}")
