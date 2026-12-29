#!/usr/bin/env python3
"""
live_dolmetscher_deepl_api.py
Echtzeit-Transkription (Deutsch/Französisch) und Übersetzung mit DeepL API.

Pipeline:
    Mikrofon -> RealtimeSTT / faster-whisper -> DeepL API (DE <-> FR)
             -> Terminalausgabe + Protokolldatei

Arch Linux:
    sudo pacman -S --needed python python-pip portaudio

    python -m venv ~/venv-dolmetscher
    source ~/venv-dolmetscher/bin/activate
    python -m pip install --upgrade pip
    python -m pip install "RealtimeSTT[faster-whisper]" requests

API-Key:
    Speichere deinen DeepL API-Key in der Datei ~/deepl.key (ohne Anführungszeichen).

Start:
    python live_dolmetscher_deepl_api.py --list-devices
    python live_dolmetscher_deepl_api.py --no-translation --model small
    python live_dolmetscher_deepl_api.py --model small --device 2

Beenden: Strg+C
"""

import argparse
import datetime
import os
import sys
import threading
from pathlib import Path

import logging

# INFO- und DEBUG-Meldungen unterdrücken
logging.basicConfig(level=logging.WARNING)

# ---------------------------------------------------------------------------
# DeepL API: Übersetzung Deutsch <-> Französisch
# ---------------------------------------------------------------------------

DEEPL_URL = "https://api-free.deepl.com/v2/translate"


def deepl_translate(text, target_lang, api_key):
    import requests
    
    headers = {
        "Authorization": f"DeepL-Auth-Key {api_key}",
        "Content-Type": "application/json",
    }
    data = {
        "text": [text],
        "target_lang": target_lang.upper(),
    }
    
    response = requests.post(DEEPL_URL, headers=headers, json=data)
    response.raise_for_status()
    
    result = response.json()
    return result["translations"][0]["text"]


def ensure_translator():
    import requests

    # DeepL API-Key aus Datei einlesen
    DEEPL_KEY_PATH = Path.home() / "deepl.key"
    if not DEEPL_KEY_PATH.exists():
        sys.exit(
            f"DeepL API-Key Datei nicht gefunden: {DEEPL_KEY_PATH}\n"
            "Speichere deinen API-Key (ohne Anführungszeichen) in dieser Datei."
        )
    DEEPL_API_KEY = DEEPL_KEY_PATH.read_text().strip()
    if not DEEPL_API_KEY:
        sys.exit(f"DeepL API-Key ist leer in: {DEEPL_KEY_PATH}")

    # Teste die API-Verbindung
    try:
        # Test-Übersetzung DE -> FR
        test_de = deepl_translate("Guten Tag, willkommen zur Versammlung.", "FR", DEEPL_API_KEY)
        print(f"Übersetzer-Test DE->FR: {test_de!r}", flush=True)

        # Test-Übersetzung FR -> DE
        test_fr = deepl_translate("Bonjour, bienvenue à la réunion.", "DE", DEEPL_API_KEY)
        print(f"Übersetzer-Test FR->DE: {test_fr!r}", flush=True)

        def translate_text(text, source_lang):
            if source_lang == "fr":
                return deepl_translate(text, "DE", DEEPL_API_KEY)
            else:
                return deepl_translate(text, "FR", DEEPL_API_KEY)

        return translate_text

    except requests.exceptions.HTTPError as exc:
        if exc.response.status_code == 403:
            sys.exit(f"DeepL API-Autorisierungsfehler: Ungültiger API-Key. {exc}")
        sys.exit(f"DeepL API-Fehler: {exc}")
    except requests.exceptions.RequestException as exc:
        sys.exit(f"DeepL API-Fehler: {exc}")


# ---------------------------------------------------------------------------
# Sprachennachweis
# ---------------------------------------------------------------------------

def detect_language(text):
    french_keywords = {"le", "la", "les", "un", "une", "des", "de", "à", "et", "est", 
                       "en", "je", "tu", "il", "elle", "nous", "vous", "ils", "elles",
                       "bonjour", "merci", "au", "du", "ce", "cette", "qui", "que",
                       "pour", "dans", "sur", "par", "avec", "pas", "plus", "mais",
                       "comme", "si", "quand", "où", "quoi", "lui", "eux"}
    
    text_lower = text.lower()
    words = text_lower.split()
    
    french_count = sum(1 for word in words if word in french_keywords)
    
    if french_count >= 2:
        return "fr"
    return "de"


# ---------------------------------------------------------------------------
# Anzeige und Protokoll
# ---------------------------------------------------------------------------

SEPARATOR = "─" * 78
_lock = threading.Lock()


def show(text: str, translation: str, lang: str):
    timestamp = datetime.datetime.now().strftime("%H:%M:%S")
    with _lock:
        print(f"\n{SEPARATOR}")
        if lang == "de":
            print(f"[{timestamp}]  DE:  \033[90m{text}\033[0m")
            if translation:
                print(f"          FR:  \033[93m{translation}\033[0m")
        else:
            print(f"[{timestamp}]  FR:  \033[93m{text}\033[0m")
            if translation:
                print(f"          DE:  \033[90m{translation}\033[0m")
        print(SEPARATOR, flush=True)


def append_log(path: str, text: str, translation: str, lang: str):
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(path, "a", encoding="utf-8") as logfile:
        if lang == "de":
            logfile.write(f"[{timestamp}] DE: {text}\n")
            if translation:
                logfile.write(f"[{timestamp}] FR: {translation}\n")
        else:
            logfile.write(f"[{timestamp}] FR: {text}\n")
            if translation:
                logfile.write(f"[{timestamp}] DE: {translation}\n")
        logfile.write("\n")


# ---------------------------------------------------------------------------
# PyAudio-Geräteliste
# ---------------------------------------------------------------------------

def list_input_devices():
    try:
        import pyaudio
    except ImportError:
        sys.exit(
            "PyAudio ist nicht installiert. Aktiviere deine venv und führe aus:\n"
            "python -m pip install pyaudio"
        )

    audio = pyaudio.PyAudio()
    try:
        print("Verfügbare PyAudio-Eingabegeräte:")
        found = False

        for index in range(audio.get_device_count()):
            device = audio.get_device_info_by_index(index)
            channels = int(device.get("maxInputChannels", 0))

            if channels > 0:
                found = True
                print(
                    f"  [{index}] {device['name']} | "
                    f"Eingangskanäle: {channels} | "
                    f"Standard-Samplerate: "
                    f"{int(device.get('defaultSampleRate', 0))} Hz"
                )

        if not found:
            print("Keine Audio-Eingabegeräte gefunden.")

        try:
            default_device = audio.get_default_input_device_info()
            print(
                "\nStandard-Eingabegerät: "
                f"[{int(default_device['index'])}] {default_device['name']}"
            )
        except Exception:
            print("\nKein Standard-Eingabegerät von PyAudio gesetzt.")
    finally:
        audio.terminate()


# ---------------------------------------------------------------------------
# Hauptprogramm
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Live-Transkription auf Deutsch/Französisch und Übersetzung mit DeepL API"
    )
    parser.add_argument(
        "--model",
        default="small",
        choices=["tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"],
        help="Whisper-Modell (Standard: small; medium für bessere Qualität)",
    )
    parser.add_argument(
        "--device",
        type=int,
        default=None,
        help="PyAudio-Eingabegeräteindex (siehe --list-devices)",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="Audio-Eingabegeräte auflisten und beenden",
    )
    parser.add_argument(
        "--log",
        default="protokoll.txt",
        help="Datei für das Sitzungsprotokoll (Standard: protokoll.txt)",
    )
    parser.add_argument(
        "--no-translation",
        action="store_true",
        help="Nur transkribieren, DeepL API nicht verwenden",
    )
    args = parser.parse_args()

    if args.list_devices:
        list_input_devices()
        return

    # Übersetzer zuerst vorbereiten, sofern gewünscht.
    translator = None
    if not args.no_translation:
        print("Initialisiere Übersetzer (DeepL API) ...", flush=True)
        translator = ensure_translator()

    log_path = os.path.abspath(args.log)
    print(f"Protokoll: {log_path}", flush=True)

    try:
        from RealtimeSTT import AudioToTextRecorder
    except ImportError as exc:
        sys.exit(
            "RealtimeSTT konnte nicht importiert werden. "
            "Aktiviere die richtige virtuelle Umgebung und installiere:\n"
            'python -m pip install "RealtimeSTT[faster-whisper]"\n'
            f"Details: {exc}"
        )

    recorder_config = {
        "model": args.model,
        "language": None,

        # Arch/Linux ohne CUDA: Whisper explizit auf CPU betreiben.
        "device": "cpu",
        "compute_type": "int8",

        # Audioeingang: None = PyAudio-Standardgerät.
        "input_device_index": args.device,
        "use_microphone": True,

        # Aufnahme / Spracherkennung
        "silero_sensitivity": 0.4,
        "post_speech_silence_duration": 0.9,
        "min_length_of_recording": 0.5,
        "min_gap_between_recordings": 0.3,

        # Keine Live-Fragmente, nur fertige Äusserungen.
        "enable_realtime_transcription": True,

        # Diagnose
        "debug_mode": False,
        "use_extended_logging": False,
        "print_transcription_time": False,
    }

    if args.device is not None:
        print(f"Verwende PyAudio-Eingabegerät [{args.device}].", flush=True)
    else:
        print("Verwende das PyAudio-Standard-Eingabegerät.", flush=True)

    def on_recording_start():
        print("")
        #print("\n[Audio] Sprache erkannt – Aufnahme läuft ...", flush=True)

    def on_recording_stop():
        print("")
        #print("\n[Audio] Sprachaufnahme beendet – transkribiere ...", flush=True)

    recorder_config["on_recording_start"] = on_recording_start
    recorder_config["on_recording_stop"] = on_recording_stop

    print(
        f"Starte RealtimeSTT: Modell={args.model}, "
        "Sprache=auto, Gerät=cpu, compute_type=int8",
        flush=True,
    )
    print(
        "Sprich einen vollständigen Satz und mache danach eine kurze Pause. "
        "Strg+C beendet das Programm.",
        flush=True,
    )

    def on_text(text):
        text = (text or "").strip()
        if not text:
            print(
                "[Hinweis] RealtimeSTT hat einen leeren Text zurückgegeben.",
                flush=True,
            )
            return

        detected_lang = detect_language(text)

        if translator is not None:
            try:
                translated = translator(text, detected_lang)
            except Exception as exc:
                translated = f"[Übersetzungsfehler: {exc}]"
        else:
            translated = ""

        show(text, translated, detected_lang)
        try:
            append_log(log_path, text, translated, detected_lang)
        except OSError as exc:
            print(f"[Warnung] Protokoll konnte nicht geschrieben werden: {exc}")

    recorder = None
    try:
        recorder = AudioToTextRecorder(**recorder_config)
        with recorder:
            while True:
                recorder.text(on_text)

    except KeyboardInterrupt:
        print(
            f"\nBeendet. Protokoll gespeichert in: {log_path}",
            flush=True,
        )
    except Exception as exc:
        print(f"\nFEHLER in RealtimeSTT: {type(exc).__name__}: {exc}", file=sys.stderr)
        print(
            "\nPrüfe insbesondere --list-devices und teste ggf. ein anderes "
            "Mikrofon mit --device NUMMER.",
            file=sys.stderr,
        )
        raise


if __name__ == "__main__":
    main()
