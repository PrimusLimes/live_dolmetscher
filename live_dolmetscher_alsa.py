#!/usr/bin/env python3
"""
live_dolmetscher.py
Echtzeit-Transkription (Deutsch) und lokale Übersetzung nach Französisch.

Pipeline:
    Mikrofon -> RealtimeSTT / faster-whisper -> Argos Translate (DE -> EN -> FR)
             -> Terminalausgabe + Protokolldatei

Arch Linux:
    sudo pacman -S --needed python python-pip portaudio

    python -m venv ~/venv-dolmetscher
    source ~/venv-dolmetscher/bin/activate
    python -m pip install --upgrade pip
    python -m pip install "RealtimeSTT[faster-whisper]" argostranslate

Start:
        python live_dolmetscher.py --no-translation --model small
    python live_dolmetscher.py --model small --alsa-device plughw:0,0

Beenden: Strg+C
"""

import argparse
import datetime
import os
import sys
import threading
import subprocess

import logging

# INFO- und DEBUG-Meldungen unterdrücken
logging.basicConfig(level=logging.WARNING)

# Argos Translate besonders ruhig stellen
logging.getLogger("argostranslate").setLevel(logging.WARNING)
logging.getLogger("argostranslate.utils").setLevel(logging.ERROR)


# ---------------------------------------------------------------------------
# Argos Translate: lokale Übersetzung Deutsch -> Englisch -> Französisch
# ---------------------------------------------------------------------------

def ensure_translator():
    import argostranslate.package as apkg
    import argostranslate.translate as atr

    logging.getLogger("argostranslate.utils").setLevel(logging.ERROR)

    def installed_pairs():
        return {
            (p.from_code, p.to_code)
            for p in apkg.get_installed_packages()
        }

    print("Installierte Argos-Pakete:", sorted(installed_pairs()), flush=True)

    required = [("de", "en"), ("en", "fr")]
    missing = [pair for pair in required if pair not in installed_pairs()]

    if missing:
        print(
            "Aktualisiere Argos-Paketindex ... "
            "(einmalig, Internetverbindung erforderlich)",
            flush=True,
        )
        apkg.update_package_index()
        available = apkg.get_available_packages()

        for from_code, to_code in missing:
            package = next(
                (
                    p for p in available
                    if (p.from_code, p.to_code) == (from_code, to_code)
                ),
                None,
            )
            if package is None:
                sys.exit(
                    f"Argos-Paket {from_code}->{to_code} wurde nicht gefunden. "
                    f"Installiert: {sorted(installed_pairs())}"
                )

            print(
                f"Installiere Argos-Paket {from_code} -> {to_code} ...",
                flush=True,
            )
            if hasattr(package, "install"):
                package.install()
            else:
                apkg.install_from_path(package.download())

    languages = {lang.code: lang for lang in atr.get_installed_languages()}

    for source, target in required:
        if source not in languages or target not in languages:
            sys.exit(
                f"Argos-Sprache {source} oder {target} fehlt. "
                f"Installierte Pakete: {sorted(installed_pairs())}"
            )
        if languages[source].get_translation(languages[target]) is None:
            sys.exit(
                f"Argos-Übersetzungsstrecke {source}->{target} fehlt. "
                f"Installierte Pakete: {sorted(installed_pairs())}"
            )

    def translate_text(text, source_lang):
        if source_lang == "fr":
            return atr.translate(text, "fr", "de")
        else:
            english = atr.translate(text, "de", "en")
            return atr.translate(english, "en", "fr")

    test_de = translate_text("Guten Tag, willkommen zur Versammlung.", "de")
    print(f"Übersetzer-Test DE->FR: {test_de!r}", flush=True)
    test_fr = translate_text("Bonjour, bienvenue à la réunion.", "fr")
    print(f"Übersetzer-Test FR->DE: {test_fr!r}", flush=True)
    return translate_text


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
        description="Live-Transkription auf Deutsch und Übersetzung nach Französisch"
    )
    parser.add_argument(
        "--model",
        default="small",
        choices=["tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"],
        help="Whisper-Modell (Standard: small; medium für bessere Qualität)",
    )
    parser.add_argument(
        "--alsa-device",
        default="plughw:0,0",
        help="ALSA-Aufnahmegerät für arecord (Standard: plughw:0,0)",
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
        help="Nur transkribieren, Argos Translate nicht laden",
    )
    args = parser.parse_args()

    if args.list_devices:
        list_input_devices()
        return

    # Übersetzer zuerst vorbereiten, sofern gewünscht.
    translator = None
    if not args.no_translation:
        print("Initialisiere Übersetzer (Argos, lokal) ...", flush=True)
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
        "device": "cpu",
        "compute_type": "int8",

        # Audio kommt extern von arecord, nicht direkt über PyAudio.
        "use_microphone": False,

        # Aufnahme / Spracherkennung
        "silero_sensitivity": 0.4,
        "post_speech_silence_duration": 0.9,
        "min_length_of_recording": 0.5,
        "min_gap_between_recordings": 0.3,

        # Keine Live-Fragmente, nur fertige Äusserungen.
        "enable_realtime_transcription": False,

        # Diagnose
        "debug_mode": False,
        "use_extended_logging": False,
        "print_transcription_time": False,
    }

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
        f"Audioeingang: arecord / ALSA-Gerät {args.alsa_device} "
        "(S16_LE, mono, 16000 Hz)",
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

    arecord = None
    stop_audio = threading.Event()
    recorder = None

    try:
        recorder = AudioToTextRecorder(**recorder_config)
        with recorder:
            command = [
                "arecord", "-q", "-D", args.alsa_device,
                "-t", "raw", "-f", "S16_LE", "-r", "16000", "-c", "1",
            ]
            print("Starte Aufnahme: " + " ".join(command), flush=True)
            try:
                arecord = subprocess.Popen(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=None,
                    bufsize=0,
                )
            except FileNotFoundError:
                sys.exit("arecord fehlt. Installiere unter Arch Linux: sudo pacman -S alsa-utils")

            def feed_audio_from_arecord():
                try:
                    while not stop_audio.is_set():
                        # 3200 Bytes = 100 ms bei 16 kHz, 16-bit, mono.
                        chunk = arecord.stdout.read(3200)
                        if not chunk:
                            if not stop_audio.is_set():
                                print("[Audio-Fehler] arecord hat den Datenstrom beendet.", file=sys.stderr, flush=True)
                            break
                        recorder.feed_audio(chunk, original_sample_rate=16000)
                except Exception as exc:
                    if not stop_audio.is_set():
                        print(f"[Audio-Fehler] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)

            audio_thread = threading.Thread(target=feed_audio_from_arecord, daemon=True)
            audio_thread.start()

            while True:
                recorder.text(on_text)

    except KeyboardInterrupt:
        print(
            f"\nBeendet. Protokoll gespeichert in: {log_path}",
            flush=True,
        )
    except Exception as exc:
        print(f"\nFEHLER in RealtimeSTT: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
    finally:
        stop_audio.set()
        if arecord is not None:
            try:
                arecord.terminate()
                arecord.wait(timeout=2)
            except Exception:
                try:
                    arecord.kill()
                except Exception:
                    pass


if __name__ == "__main__":
    main()
