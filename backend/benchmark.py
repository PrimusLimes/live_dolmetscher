"""Small repeatable latency check for translation engines.

Example: python -m backend.benchmark --engine opus-mt --text "Guten Tag"
"""

from __future__ import annotations

import argparse
import json
import time

from .config import SettingsStore, detect_language, opposite_language
from .engines import create_translator


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", choices=["argos", "opus-mt", "deepl", "supertext"], required=True)
    parser.add_argument("--text", default="Guten Tag, willkommen zur Versammlung.")
    parser.add_argument("--source", choices=["de", "fr"], default=None)
    parser.add_argument("--target", choices=["de", "fr"], default=None)
    args = parser.parse_args()

    settings = SettingsStore().get()
    settings["translation_engine"] = args.engine
    source = args.source or detect_language(args.text)
    target = args.target or opposite_language(source)
    translator = create_translator(settings)
    if translator is None:
        raise SystemExit("Keine Engine ausgewählt")
    started = time.perf_counter()
    translated = translator.translate(args.text, source, target)
    elapsed = time.perf_counter() - started
    print(json.dumps({
        "engine": args.engine,
        "source_lang": source,
        "target_lang": target,
        "seconds": round(elapsed, 4),
        "characters": len(args.text),
        "translation": translated,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
