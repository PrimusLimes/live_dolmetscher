# Live Dolmetscher

> **[Forgejo Releases und Builds](https://git.marcelth.ch/thm/live_dolmetscher/releases)**
>
> [Release- und Build-Übersicht](docs/releases.md) · [Messkonzept](docs/measurement-concept.md)

## Ziel und Zweck

**Live Dolmetscher** wandelt gesprochenen Text in Echtzeit in Transkripte und
Übersetzungen um. Die Anwendung ist für Situationen gedacht, in denen zwei oder
mehr Personen ohne gemeinsame Sprache miteinander sprechen müssen – etwa bei
Gesprächen, Meetings, Workshops oder anderen Alltagssituationen.

Das Projekt verbindet drei Ebenen:

1. **Audioaufnahme:** Browser-Mikrofon oder native Audioeingänge des Backend-Systems.
2. **Transkription:** lokale Modelle über RealtimeSTT oder eine OpenRouter-STT-API.
3. **Übersetzung:** lokale Engines wie Argos und OPUS-MT oder Cloud-Dienste wie
   DeepL und Supertext.

Das Frontend ist eine Quasar/Vue-3-Anwendung. Das Backend ist ein FastAPI-Dienst;
Audio wird als PCM16-Mono-Stream mit 16 kHz über den WebSocket-Endpunkt
`/ws/audio` übertragen. Transkript und Übersetzung werden als zusammengehörige
Blöcke im Gesprächsverlauf angezeigt.

Der Fokus liegt auf einer flexiblen, lokal betreibbaren Lösung. Lokale Modelle
können ohne Cloud-API verwendet werden; für DeepL, Supertext und OpenRouter-STT
werden Netzwerkzugriff und gegebenenfalls API-Schlüssel benötigt. Audio wird nur
für die ausgewählte STT-Engine verwendet; bei OpenRouter-STT wird es an OpenRouter
gesendet. Übersetzungsengines erhalten den transkribierten Text.

## Voraussetzungen

| Einsatz | Voraussetzungen |
| --- | --- |
| **Docker Compose** | Docker mit Compose-Plugin; Node.js und Python werden auf dem Host nicht benötigt |
| **Native Backend-Installation** | Python 3.12 oder neuer, pip und ein virtuelles Environment; für native Audioeingänge zusätzlich PortAudio/ALSA |
| **Frontend und Entwicklung** | Node.js **24 oder neuer** und npm; Quasar 3 wird verwendet |
| **Electron** | Plattformabhängige Host-Abhängigkeiten; für Linux-AppImage ein glibc-basiertes Node-24-System |
| **Android mit Capacitor** | Java 21 und ein Android SDK über `ANDROID_HOME` |
| **iOS mit Capacitor** | macOS mit Xcode; ein iOS-Build ist auf Linux nicht möglich |
| **Browser-Mikrofon** | HTTPS oder `localhost`/`127.0.0.1`; eine Browser-Berechtigung für das Mikrofon |
| **Cloud-Engines** | Netzwerkzugriff und optional `DEEPL_API_KEY`, `SUPERTEXT_API_KEY` oder `OPENROUTER_API_KEY` |

Für native PyAudio-/ALSA-Eingänge können zusätzliche Systempakete benötigt
werden. Auf Arch Linux beispielsweise:

```sh
sudo pacman -S --needed portaudio alsa-utils
```

## Releases und Builds

Die fertigen Downloads werden über die Forgejo-Release-Seite bereitgestellt:

**[Forgejo Releases und Builds öffnen](https://git.marcelth.ch/thm/live_dolmetscher/releases)**

Die [Release-Übersicht](docs/releases.md) beschreibt die Artefakte und den
Veröffentlichungsprozess. Der Workflow
[`.forgejo/workflows/release.yml`](.forgejo/workflows/release.yml) wird bei einem
Push eines Tags im Format `v*` ausgeführt. Er prüft das Backend, baut SPA, PWA
und Linux-AppImage und lädt die Dateien einschließlich `SHA256SUMS` als
Release-Assets hoch. Das Web-ZIP enthält zusätzlich eine `README.md` mit
Startanleitung; `index.html` darf nicht per `file://` geöffnet werden. Details
stehen in der [Web-ZIP-Anleitung](docs/releases.md#web-zip-verwenden).

Ein Release wird beispielsweise so erstellt:

```sh
git tag v1.0.0
git push origin v1.0.0
```

Dafür werden ein Forgejo-Runner mit Actions und dem Label `docker` sowie eine
**Authorized Integration** für den Release-Upload benötigt. Die Einrichtung ist in
der [Release-Übersicht](docs/releases.md#release-veröffentlichen) beschrieben. Der
Workflow verwendet OIDC/JWT statt eines langlebigen persönlichen Tokens; die
Audience wird als Repository-Variable `RELEASE_AUDIENCE` hinterlegt. Windows- und
macOS-Builds benötigen zusätzliche plattformspezifische Runner und sind in dieser
ersten Pipeline nicht enthalten.

## Installation

### Docker Compose – empfohlene Web-Installation

```sh
cp .env.example .env
# optional: API-Schlüssel und Ports in .env eintragen
docker compose up --build
```

Die Webanwendung ist anschließend unter
**<http://localhost:8080>** erreichbar; das Backend lauscht standardmäßig auf
**<http://127.0.0.1:8000>**.

Für einen PWA-Build:

```sh
WEB_MODE=pwa docker compose up --build
```

Für ein schlankeres Backend-Image ohne lokale Engines:

```sh
INSTALL_ENGINES=0 docker compose up --build
```

Frontend und Backend sind standardmäßig nur an `127.0.0.1` gebunden. Für einen
LAN-Zugriff müssen Bind-Adressen, Authentifizierung und HTTPS ausdrücklich
konfiguriert werden. Ein nicht authentifizierter Backend-Zugriff sollte nicht im
Netz exponiert werden.

**Wichtig für das Browser-Mikrofon:** Auf demselben Rechner sind
`http://localhost:8080` und `http://127.0.0.1:8080` geeignet. Bei einem Aufruf über
`http://<IP>:8080` oder eine andere LAN-Adresse ist HTTPS über einen Reverse Proxy
erforderlich. Nur `WEB_BIND=0.0.0.0` zu setzen schaltet das Mikrofon nicht frei.
Für den Modus `stream` wird kein `/dev/snd`-Device im Container benötigt; der
Browser nimmt das Mikrofon auf.

### Web-ZIP verwenden

Das Release-Archiv `live-dolmetscher-web.zip` enthält eine `README.md` mit der
Startanleitung. **Nicht `index.html` per `file://` öffnen**, sondern den Build über
HTTP bereitstellen:

```sh
unzip live-dolmetscher-web.zip -d live-dolmetscher-web
cd live-dolmetscher-web
python3 -m http.server 8080
```

Danach `http://localhost:8080` im Browser öffnen. Für den dauerhaften Betrieb
empfehlen wir Docker Compose oder einen Reverse Proxy mit SPA-Fallback. Das
Backend muss zusätzlich laufen und erreichbar sein.

### Native Backend-Installation

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt

# Zusätzlich für lokale Transkriptions- und Übersetzungsengines:
python -m pip install --extra-index-url https://download.pytorch.org/whl/cpu \
  -r backend/requirements-engines.txt

python -m backend
```

Der Dienst lauscht standardmäßig auf `http://127.0.0.1:8000`. Einstellungen werden
standardmäßig in `~/.config/live-dolmetscher/settings.json` gespeichert. Die
alten `live_dolmetscher*.py`-CLI-Einstiegspunkte bleiben als Kompatibilitätsschnittstelle
verfügbar.

### Frontend entwickeln

```sh
cd frontend
npm ci
npm run dev
```

Die Backend-Adresse kann in den Einstellungen oder beim Build über `VITE_API_URL`
gesetzt werden. Für Web- und Mobile-Builds muss das Backend erreichbar sein;
lokale Modelle laufen auf dem Backend-System, nicht automatisch im Browser oder
auf dem Handy.

### Electron Desktopanwendung

```sh
cd frontend
npm run dev:electron       # Entwicklung mit Backend-Sidecar
npm run build:electron     # lauffähiger Packager-Ordner
npm run build:electron:linux  # Linux-AppImage mit Desktop-Integration
```

Die Ausgaben liegen unter `frontend/dist/electron/`. Für einen paketierten
Desktop-Build kann die Backend-Sidecar-Binärdatei über
`LIVE_DOLMETSCHER_BACKEND` bereitgestellt werden. Der Linux-AppImage-Build enthält
einen Desktop-Eintrag, ein Icon und eine Wayland-kompatible App-ID; der normale
Packager-Build installiert keinen GNOME/Wayland-Launcher-Eintrag.

### Mobile Builds

```sh
cd frontend
npm run build:capacitor:android
npm run build:capacitor:ios
```

Für Android werden Java 21 und `ANDROID_HOME` benötigt, beispielsweise:

```sh
JAVA_HOME=/path/to/jdk-21 ANDROID_HOME=/path/to/android-sdk \
  npm run build:capacitor:android
```

iOS-Builds benötigen macOS und Xcode.

### Erster Start

1. Backend und Frontend starten.
2. In den Einstellungen die Audioquelle und die Transkriptions- sowie
   Übersetzungsengine auswählen.
3. Bei **Browser-Mikrofon (stream)** den Mikrofonzugriff im Browser erlauben.
4. Auf **Start** klicken und das Gespräch beginnen.

Bei **PyAudio (Backend)** oder **ALSA (Backend)** wird stattdessen das native
Audioeingangsgerät des Backend-Systems verwendet.

## Entwicklung und Verifikation

```sh
# Backend-Tests
python -m unittest discover -s backend/tests -v

# Frontend
cd frontend
npm run typecheck
npm run build
npm run build:pwa
npm run build:electron

# Docker-Konfiguration prüfen
cd ..
docker compose config
```

Für einen Vergleich der lokalen Engines:

```sh
python -m backend.benchmark --engine argos
python -m backend.benchmark --engine opus-mt
```

Die Projektstruktur ist:

```text
backend/                 FastAPI, Audio, STT, Übersetzung und Tests
frontend/                Quasar/Vue-Oberfläche, PWA, Electron und Capacitor
docs/                    Messkonzept und Release-Übersicht
.forgejo/workflows/      Forgejo-Actions-Workflows
Dockerfile.backend       Backend-Image
Dockerfile.frontend      Frontend-Image
docker-compose.yaml      Web-/PWA-Deployment
```

## API-Endpunkte (Auswahl)

| Endpunkt | Zweck |
| --- | --- |
| `GET /api/health` | Backend- und Audiozustand prüfen |
| `GET /api/settings` | Öffentliche Einstellungen laden |
| `PUT /api/settings` | Einstellungen speichern |
| `POST /api/translate` | Manuellen Text übersetzen |
| `GET /api/devices` | Native Audiogeräte auflisten |
| `GET /api/openrouter/models` | OpenRouter-STT-Modelle laden |
| `GET /api/test-measurements` | Messdaten filtern und abrufen |
| `DELETE /api/test-measurements` | Messdaten zurücksetzen |
| `WS /ws/audio` | Audio-Stream und Live-Ereignisse |

## Environment Variables und Konfiguration

Die folgenden Variablen werden für Docker Compose, den Backend-Prozess oder die
jeweiligen Build-Tools verwendet. Einstellungen, die in der Oberfläche geändert
werden können, liegen zusätzlich in der Settings-Datei; UI-Präferenzen wie Theme,
Transkriptfarben und Schriftgröße werden nur lokal im Browser/Electron über
`localStorage` gespeichert.

| Variable | Standard / Einsatz |
| --- | --- |
| `DEEPL_API_KEY` | Optional; API-Schlüssel für DeepL |
| `SUPERTEXT_API_KEY` | Optional; API-Schlüssel für Supertext |
| `OPENROUTER_API_KEY` | Optional; API-Schlüssel für OpenRouter STT |
| `WEB_BIND` | `127.0.0.1`; Bind-Adresse des Frontend-Containers |
| `WEB_PORT` | `8080`; Host-Port des Frontends |
| `BACKEND_BIND` | `127.0.0.1`; Bind-Adresse des Backend-Containers |
| `BACKEND_PORT` | `8000`; Host-Port des Backends |
| `INSTALL_ENGINES` | `1`; mit `0` nur Cloud-APIs im Backend-Image |
| `WEB_MODE` | `spa` oder `pwa`; Frontend-Build für Docker |
| `LIVE_DOLMETSCHER_CONFIG` | Optionaler kompletter Pfad zur Settings-JSON-Datei |
| `LIVE_DOLMETSCHER_CONFIG_DIR` | `/config` in Docker; Verzeichnis der Settings-Datei |
| `LIVE_DOLMETSCHER_MODEL_CACHE` | `/models` in Docker; Cache für lokale Modelle |
| `LIVE_DOLMETSCHER_LOG_PATH` | `/logs/protokoll.txt` in Docker; Logdatei |
| `LIVE_DOLMETSCHER_DB_PATH` | `/data/test-measurements.db` in Docker; SQLite-Messdaten |
| `LIVE_DOLMETSCHER_BACKEND` | Optional; Backend-Sidecar für Electron |
| `LIVE_DOLMETSCHER_REPO_ROOT` | Optional; Repository-Wurzel für Electron-Entwicklung |
| `VITE_API_URL` | Optional; Backend-URL beim Frontend-Build |

Standardpfade außerhalb von Docker:

- Settings: `~/.config/live-dolmetscher/settings.json`
- Messdaten: `~/.local/share/live-dolmetscher/test-measurements.db`
- Logdatei: `protokoll.txt` im konfigurierten Arbeitsverzeichnis

**Sicherheit:** `.env` und echte API-Schlüssel niemals committen. Die API liefert
Schlüssel nicht im öffentlichen Settings-Payload zurück; konfigurierte Schlüssel
werden nur als Flags angezeigt. Leere Passwortfelder in den Einstellungen
behalten den gespeicherten Schlüssel bei.

## Funktionen und Features

### Audio und Transkription

- **Browser-Mikrofon (`stream`):** PCM16-Mono-Audio mit 16 kHz über WebSocket.
- **Native Audioeingänge:** PyAudio und ALSA werden vom Backend übernommen.
- **Lokale STT:** RealtimeSTT mit faster-whisper; Modellname oder Modellpfad ist
  frei konfigurierbar.
- **OpenRouter STT:** finale Transkription über die OpenRouter-Audio-API; der
  Key wird serverseitig verwendet und nicht an das Frontend zurückgegeben.
- **Live-Preview:** interimistische RealtimeSTT-Ergebnisse sind vom finalen
  Transkript getrennt; für OpenRouter-STT ist die Live-Preview deaktiviert.
- **Server-Zustände:** unter anderem `listening`, `recording`, `transcribing`,
  `inactive` und `stopped`.

### Übersetzung und Sprachmodi

- **Argos:** lokale DE↔EN↔FR-Pivot-Übersetzung.
- **OPUS-MT:** direkte Modelle für Deutsch und Französisch.
- **DeepL und Supertext:** Cloud-Übersetzung mit optionalem API-Schlüssel.
- **Kein Übersetzer:** Transkript ohne automatische Übersetzung anzeigen.
- **Automatischer Sprachmodus:** STT und Quellsprache erkennen die Sprache
  automatisch; die Zielsprache kann während des Gesprächs gewechselt werden.
- **Manueller Sprachmodus:** festes Sprachpaar mit wechselbarer Richtung für
  neue Segmente, ohne die gespeicherte Konfiguration zu überschreiben.
- **23 Sprachcodes:** Die Auswahl ist auf den gemeinschaftlich von Qwen3-ASR und
  Supertext unterstützten Bereich begrenzt; die tatsächliche Übersetzung hängt
  zusätzlich von der gewählten Engine ab.

### Oberfläche und Gesprächsverlauf

- Responsive Quasar/Vue-Oberfläche für Web, PWA, Desktop und Mobile.
- Gesprächsverlauf mit Originaltext und Übersetzung als getrennte Blöcke.
- Manuelle Textübersetzung über `POST /api/translate`.
- Transkript-Farben, Sichtbarkeit der Übersetzung und Schriftgröße von 12–32 px.
- Fullscreen-Ansicht und Sprung zur neuesten Nachricht.
- Backend- und Serverstatus direkt in der Hauptansicht.
- Ja/Nein-Dialog beim Verlassen der Einstellungen mit ungespeicherten Änderungen.
- Beim Ändern von Audio-/Whisper-Einstellungen während einer laufenden Session
  wird der Recorder über den vorhandenen WebSocket-`start`-Control neu gestartet.

### Test-Modus und Benchmarks

Der Test-Modus misst pro Segment:

- Recording-Start bis zur finalen Transkription,
- Transkription bis zur Übersetzung,
- Recording-Start bis zur fertigen Übersetzung.

Die Messdaten werden in SQLite gespeichert. Die Seite **Testergebnisse** bietet
Filter nach Engine, Modell, Compute-Device/-Type, Datumsbereich, Textsuche und
maximaler Gesamtzeit sowie eine sortierbare, per Ziehgriff verstellbare Tabelle.
Filter und Spaltenbreiten werden lokal gespeichert; Benchmark-Werte umfassen
Anzahl, Durchschnitt, p95, Minimum und Maximum. Details siehe
[Messkonzept](docs/measurement-concept.md).

### Deployment und API

- SPA-, PWA-, Docker-, Electron- und Capacitor-Builds.
- WebSocket-Endpunkt `/ws/audio` für Audio-Steuerung und Ereignisse.
- HTTP-Endpunkte für Health, Settings, Translation, Geräte, OpenRouter-Modelle
  und Test-Messungen.
- Docker-Volumes für Modelle, Konfiguration, Logs und Messdaten.
- MIT-lizenziertes Projekt; Details in [`LICENSE`](LICENSE).
