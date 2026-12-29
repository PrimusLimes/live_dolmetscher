# Live Dolmetscher

Live-Transkription (DE/FR) mit wählbarer Übersetzung. Die Oberfläche ist eine
Quasar/Vue-Anwendung; Transkription und Übersetzung laufen im Python-Backend.

## Backend starten

```sh
# Unter Arch Linux für native Audioeingänge zusätzlich:
sudo pacman -S --needed portaudio alsa-utils
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
# Für lokale Engines und/native Audio zusätzlich:
python -m pip install --extra-index-url https://download.pytorch.org/whl/cpu \
  -r backend/requirements-engines.txt
python -m backend
```

Der Dienst lauscht auf `http://127.0.0.1:8000`. Einstellungen werden standardmäßig
in `~/.config/live-dolmetscher/settings.json` gespeichert. API-Schlüssel können
auch über `DEEPL_API_KEY`, `SUPERTEXT_API_KEY` und `OPENROUTER_API_KEY` gesetzt werden.

Wichtige Endpunkte:

- `GET /api/health`
- `GET|PUT /api/settings`
- `POST /api/translate`
- `GET /api/devices`
- WebSocket `/ws/audio` für Live-Audio und Ereignisse

Die alten `live_dolmetscher*.py`-Skripte bleiben als CLI-Kompatibilität verfügbar.

## Quasar entwickeln und bauen

Für das Frontend wird **Node.js 24 oder neuer** verwendet. Das Docker-Frontend-Image
verwendet ebenfalls `node:24-alpine`. Mit Quasar 3 werden `defineConfig` und
`defineRouter` aus `#q-app` verwendet; die PWA-Dateien heißen `register-sw.ts`
und `sw/custom-sw.ts`.

```sh
cd frontend
npm install
npx quasar dev
npx quasar build                 # Web/SPA
npx quasar build -m pwa          # Progressive Web App
npx quasar build -m electron     # Desktop (Host-Abhängigkeiten beachten)
npx quasar build -m capacitor    # Mobile (Plattform-SDKs beachten)
```

Die Backend-URL wird über `VITE_API_URL` oder die Einstellungen-Seite gesetzt.
Für Web/Mobile muss das Backend erreichbar sein; lokale Modelle laufen dort,
nicht automatisch im Browser oder auf dem Handy.

Der Electron-Entwicklungsbuild startet `python -m backend` als Sidecar und wartet
auf dessen Health-Endpunkt. Für ein paketiertes Desktop-Build kann die Sidecar-
Binärdatei über `LIVE_DOLMETSCHER_BACKEND` oder `electron-builder`/
`extraResources` bereitgestellt werden. Android mit Capacitor 7 benötigt Java 21
und ein installiertes Android SDK (`ANDROID_HOME`); iOS-Builds benötigen
macOS/Xcode.

Für eine Linux-AppImage mit Desktop-Eintrag, Icon und Wayland-kompatibler
App-ID wird die separate Builder-Variante verwendet:

```sh
cd frontend
npm run build:electron:linux
```

Die Datei wird unter `frontend/dist/electron/Packaged/` erzeugt. Der normale
`npm run build:electron`-Packager-Build bleibt für den lauffähigen Ordner
verfügbar und kopiert das Fenstericon ebenfalls als echte Ressource nach
`resources/icon.png`; er installiert keinen GNOME/Wayland-Launcher-Eintrag.

## Darstellung und Scrollverlauf

Die Hauptansicht zeigt einen terminalartigen Gesprächsverlauf. Jede neue
Transkription wird als Block angehängt; die Übersetzung steht direkt darunter
in einer eigenen Farbe. In den Einstellungen lässt sich die Übersetzung im
Verlauf ausblenden. Theme, Originaltext-, Übersetzungs- und Hintergrundfarben
sind einstellbar (`System`, `Dunkel`, `Hell`). Der Transkriptbereich kann per
Fullscreen-Schalter vergrößert werden; kleine **+ / −**-Knöpfe verändern die
Schriftgröße zwischen 12 und 32 Pixeln. Diese Darstellungs-Einstellungen
werden lokal im Browser/Electron gespeichert und nicht an das Backend gesendet.

## Docker Compose (Web-Build)

```sh
cp .env.example .env             # optional, echte Schlüssel nicht committen
docker compose up --build
```

Für den PWA-Build stattdessen `WEB_MODE=pwa docker compose up --build` verwenden.
Die Webanwendung ist dann unter `http://localhost:8080` erreichbar. Frontend und
Backend sind standardmäßig nur an `127.0.0.1` gebunden (`WEB_BIND` beziehungsweise
`BACKEND_BIND`). Für einen LAN-Zugriff müssen Bind-Adressen, Authentifizierung und
HTTPS ausdrücklich konfiguriert werden.

**Browser-Mikrofon (`stream`):** Der Browser nimmt das Mikrofon auf und sendet die
Audiodaten per WebSocket an das Backend. Dafür wird kein `/dev/snd`-Device im
Container benötigt. Browser erlauben `getUserMedia` nur in einem sicheren Kontext:
`http://localhost:8080` und `http://127.0.0.1:8080` funktionieren auf demselben
Rechner; bei einem Aufruf über `http://<IP>:8080` oder eine andere LAN-Adresse ist
HTTPS über einen Reverse Proxy erforderlich. Nur `WEB_BIND=0.0.0.0` zu setzen
schaltet das Mikrofon nicht frei. Nach einer blockierten Berechtigung den Zugriff
im Browser erlauben und die Seite neu laden.

`INSTALL_ENGINES=0` erzeugt ein schlankeres Image nur für Cloud-APIs. Bei
geänderten Requirements oder Frontend-Assets und einem veralteten Image-Cache
kann `docker compose build --no-cache` verwendet werden.

## Engines

- **Argos:** lokale DE↔EN↔FR-Pivot-Übersetzung; fehlende Pakete werden bei Bedarf
  heruntergeladen. Torch/TorchAudio sind auf 2.5.1 fixiert, da die mitgelieferten
  Argos/Stanza-Legacy-Checkpoints mit PyTorch ≥ 2.6 nicht lesbar sind. Das
  Docker-Image verwendet CPU-only-Wheels; für CUDA ist ein separates Torch-Paket
  erforderlich.
- **OPUS-MT:** direkte Modelle `Helsinki-NLP/opus-mt-de-fr` und
  `Helsinki-NLP/opus-mt-fr-de`, ausgeführt mit CTranslate2 und SentencePiece.
- **DeepL:** DeepL-Free- oder Pro-Endpunkt mit API-Schlüssel.
- **Supertext:** v1 `/translate/ai/text` mit API-Schlüssel; regionale Zielcodes
  werden automatisch abgebildet. Der verzögerte Humans-review-Endpunkt wird nicht
  für Live-Untertitel verwendet.

Die Geschwindigkeit und Qualität der lokalen Engines sollte mit demselben Audio
bzw. denselben Sätzen verglichen werden:

```sh
python -m backend.benchmark --engine argos
python -m backend.benchmark --engine opus-mt
```

API-Engines benötigen Netzwerkzugriff; Supertext kann Kosten und Rate-Limits
verursachen.

### Transkription: lokale Modelle und OpenRouter

Die Einstellung **Transkriptions-Engine** trennt zwei Wege:

- **Lokal (RealtimeSTT):** `model` ist bewusst kein festes Auswahlfeld mehr. Neben
  den bekannten Whisper-Namen können weitere von RealtimeSTT unterstützte
  Modellnamen oder Modellpfade per Freitext eingetragen werden. Nicht jedes
  beliebige Modell ist automatisch kompatibel; RealtimeSTT muss das jeweilige
  Modell beziehungsweise den Engine-Typ unterstützen.
- **OpenRouter STT:** `openrouter_model` enthält die OpenRouter-Modell-ID, zum
  Beispiel `openai/whisper-1`. Der Button **OpenRouter-Modelle laden** ruft
  `GET /api/openrouter/models` auf und zeigt den aktuellen STT-Katalog. Zusätzlich
  kann eine beliebige Modell-ID für Tests eingegeben werden; sie wird nicht vorab
  in der Applikation hardcodiert.

Für OpenRouter werden `openrouter_api_url`, `openrouter_model` und der serverseitig
redacted `openrouter_api_key` verwendet. Das Backend sendet die aufgenommene Audio-
Sequenz an `POST /api/v1/audio/transcriptions`. Netzwerkzugriff, ein gültiger Key
und mögliche Nutzungskosten sind erforderlich. Diese Integration unterstützt die
finale Transkription; Live-Preview wird für OpenRouter deaktiviert. RealtimeSTT wird
weiterhin für Audioaufnahme und VAD benötigt, auch wenn kein lokales Whisper-Modell
geladen wird. Der Key kann optional über `OPENROUTER_API_KEY` bereitgestellt werden.

### Sprachmodi und Richtung

Die Einstellungen bieten zwei Modi:

- **Automatische Spracherkennung:** Transkriptions- und Quellsprache stehen auf
  `auto`. Die von STT erkannte Sprache wird für die Übersetzung verwendet. Die
  Zielsprache kann in den Einstellungen und direkt im Gesprächsverlauf geändert
  werden. Erkennt STT dieselbe Sprache wie das aktuell gesetzte Ziel, wird die
  zuletzt verwendete Quellsprache als neue Zielsprache übernommen. Diese
  Runtime-Änderung wird nicht in die gespeicherte Konfigurationsdatei geschrieben.
- **Manuelle Sprachpaare:** Ein gemeinsames Feld für Quell- und
  Transkriptionssprache sowie eine unterschiedliche Zielsprache. Im
  Gesprächsverlauf tauscht **Richtung tauschen** Quelle und Ziel für die
  folgenden Segmente. Auch dieser Wechsel ist nur runtime und überschreibt nicht
  die gespeicherten Einstellungen.

Die Sprachauswahl ist auf die **23 Sprachen** begrenzt, die sowohl in der
[Qwen3-ASR-Hauptsprachliste](https://github.com/QwenLM/Qwen3-ASR/blob/c17a131f/README.md)
als auch bei Supertext unterstützt werden. Die STT-Spracherkennung wird an die
Übersetzung weitergereicht. Im Sprachpaare-Modus startet der Toggle den Recorder
mit der neuen STT-Sprache neu; bereits eingehende Segmente behalten ihre
ursprüngliche Richtung. Argos und OPUS-MT unterstützen weiterhin nur DE/FR;
bei anderen Sprachpaaren müssen eine kompatible Cloud-Engine oder ein anderer
Translationsadapter verwendet werden. Deren tatsächliche Sprachunterstützung
hängt vom jeweiligen Anbieter ab.

## Live-Preview und Test-Modus

**Live-Preview** zeigt den interimistischen RealtimeSTT-Text während des Sprechens.
Die finale Transkription wird erst nach dem Satz als eigener Block übernommen;
beide Texte sind daher nicht identisch. Der Gesprächsverlauf zeigt zusätzlich den
Server-Zustand (`listening`, `recording`, `transcribing`, `inactive` oder `stopped`).

Der **Test-Modus** misst pro Satz:

- Recording-Start bis zur finalen Transkription,
- Aufruf der Übersetzungsengine bis zum Ende der Übersetzung,
- Recording-Start bis zum Ende der Übersetzung (Gesamtzeit).

Die Zeiten erscheinen unter dem jeweiligen Transkriptblock. Text, Übersetzung,
Einstellungen und Zeiten werden in SQLite gespeichert. Der Standardpfad ist
`~/.local/share/live-dolmetscher/test-measurements.db`; in Docker wird `/data`
als Volume verwendet. Abruf über `GET /api/test-measurements` mit Filtern für
Engine, Modell, Device/Type, Datumsbereich, Volltextsuche und maximale Gesamtzeit
sowie `DELETE /api/test-measurements` zum Zurücksetzen. Details siehe
[`docs/measurement-concept.md`](docs/measurement-concept.md).

Die Frontend-Seite `/test-results` (Navigation: **Testergebnisse**) kombiniert die
API mit einer Benchmark-Analyse:

- Filter-Panel mit serverseitiger Einschränkung, lokalen Speicher-Schaltern und
  einem Button „Messdaten löschen“.
- Gespeicherte Filter werden in `localStorage` persistiert und beim Öffnen
  automatisch geladen.
- Benchmark-Karte mit Anzahl, Durchschnitt, p95-, Min- und Max-Werten.
- Darunter eine kompakte, sortierbare native HTML-Tabelle mit Datum, Text,
  Übersetzung, Recording→Text, Text→Übersetzung, Gesamtzeit, Whisper-Modell,
  Compute-Device/-Type und Übersetzungs-Engine. Datum, Text und Übersetzung haben
  breitere Standardbreiten. Alle Spaltenbreiten lassen sich per Ziehgriff am
  Spaltenkopf ändern und via **Standardbreiten** zurücksetzen.
Beim Verlassen der Einstellungen mit ungespeicherten Änderungen erscheint eine
Ja/Nein-Frage: **Ja** speichert vorher, **Nein** verwirft die Änderungen.
Beim Ändern von Whisper-/Audio-Einstellungen während einer laufenden Session
startet die Audio-Session mit dem neuen Modell neu.

## Verifikation

```sh
python -m unittest discover -s backend/tests -v
cd frontend
npm run typecheck
npm run build
npm run build:pwa
npm run build:electron
```

Für Android werden Java 21 und `ANDROID_HOME` benötigt, beispielsweise:

```sh
JAVA_HOME=/path/to/jdk-21 ANDROID_HOME=/path/to/android-sdk \
  npm run build:capacitor:android
```

`docker compose config` validiert das Compose-Setup. Die Web- und Backend-Images
können mit `docker compose up --build` gestartet werden; für entfernte
Mikrofonzugriffe ist HTTPS erforderlich.
