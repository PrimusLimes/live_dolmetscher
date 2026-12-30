# Live Dolmetscher

> **[Forgejo Releases and Builds](https://git.marcelth.ch/thm/live_dolmetscher/releases)**
>
> [Release and Build Overview](docs/releases.md) · [Measurement Concept](docs/measurement-concept.md)

## Goal and Purpose

**Live Dolmetscher** converts spoken text into transcripts and
translations in real time. The application is intended for situations where two
or more people who do not share a common language need to communicate with
each other – for example, in conversations, meetings, workshops, or other
everyday situations.

The project combines three layers:

1. **Audio input:** Browser microphone or native audio inputs of the backend system.
2. **Transcription:** Local models via RealtimeSTT or an OpenRouter STT API.
3. **Translation:** Local engines such as Argos and OPUS-MT or cloud services such
   as DeepL and Supertext.

The frontend is a Quasar/Vue-3 application. The backend is a FastAPI service;
audio is transmitted as a PCM16 mono stream at 16 kHz over the WebSocket endpoint
`/ws/audio`. Transcripts and translations are displayed as coherent blocks in the
conversation history.

The focus is on a flexible, locally runnable solution. Local models can be used
without a cloud API; DeepL, Supertext, and OpenRouter STT require network access
and, if necessary, API keys. Audio is only used for the selected STT engine; for
OpenRouter STT, it is sent to OpenRouter. Translation engines receive the
transcribed text.

## Prerequisites

| Use Case | Prerequisites |
| --- | --- |
| **Docker Compose** | Docker with the Compose plugin; Node.js and Python are not required on the host |
| **Native Backend Installation** | Python 3.12 or newer, pip, and a virtual environment; for native audio inputs, PortAudio/ALSA is also required |
| **Frontend and Development** | Node.js **24 or newer** and npm; Quasar 3 is used |
| **Electron** | Platform-dependent host dependencies; for Linux AppImage, a glibc-based Node-24 system |
| **Android with Capacitor** | Java 21 and an Android SDK via `ANDROID_HOME` |
| **iOS with Capacitor** | macOS with Xcode; iOS builds are not possible on Linux |
| **Browser Microphone** | HTTPS or `localhost`/`127.0.0.1`; browser permission for the microphone |
| **Cloud Engines** | Network access and optional `DEEPL_API_KEY`, `SUPERTEXT_API_KEY` or `OPENROUTER_API_KEY` |

Additional system packages may be required for native PyAudio/ALSA inputs
(e.g. on Arch Linux:

```sh
sudo pacman -S --needed portaudio alsa-utils
```

## Releases and Builds

The finished downloads are provided via the Forgejo release page:

**[Open Forgejo Releases and Builds](https://git.marcelth.ch/thm/live_dolmetscher/releases)**

The [Release Overview](docs/releases.md) describes the artefacts and the
release process. The workflow
[`.forgejo/workflows/release.yml`](.forgejo/workflows/release.yml) is triggered
by a push of a tag in the format `v*`. It checks the backend, builds SPA, PWA
and Linux AppImage and uploads the files including `SHA256SUMS` as release
assets. Web and PWA ZIPs each contain a `README.md` with start instructions;
`index.html` must not be opened via `file://`. Details are in the [Web ZIP
Usage](docs/releases.md#web-zip-verwenden) and the [PWA ZIP Usage](docs/releases.md#pwa-zip-verwenden).

A release is created like this, for example:

```sh
git tag v1.0.0
git push origin v1.0.0
```

This requires a Forgejo runner with Actions and the label `docker` as well as an
**Authorized Integration** for the release upload. The setup is described in the
[Release Overview](docs/releases.md#release-veröffentlichen). The workflow uses
OIDC/JWT instead of a long-lived personal token; the audience is stored as the
repository variable `RELEASE_AUDIENCE`. Windows and macOS builds require additional
platform-specific runners and are not included in this first pipeline.

## Installation

### Docker Compose – Recommended Web Installation

```sh
cp .env.example .env
# optional: Enter API keys and ports in .env
docker compose up --build
```

The web application is then accessible at
**<http://localhost:8080>**; the backend listens by default at
**<http://127.0.0.1:8000>**.

For a PWA build:

```sh
WEB_MODE=pwa docker compose up --build
```

For a slimmer backend image without local engines:

```sh
INSTALL_ENGINES=0 docker compose up --build
```

Frontend and backend are bound to `127.0.0.1` by default. For LAN access,
Bind addresses, authentication and HTTPS must be explicitly configured.
Unauthenticated backend access should not be exposed to the network.

**Important for browser microphone:** On the same machine,
`http://localhost:8080` and `http://127.0.0.1:8080` are suitable. When calling via
`http://<IP>:8080` or another LAN address, HTTPS over a reverse proxy is
required. Setting `WEB_BIND=0.0.0.0` alone does not enable the microphone.
The `stream` mode does not require a `/dev/snd` device in the container; the
browser captures the microphone.

### Using the Web-ZIP

The release archive `live-dolmetscher-web.zip` contains a `README.md` with
startup instructions. Do not open `index.html` via `file://`, but serve the
build over HTTP:

```sh
unzip live-dolmetscher-web.zip -d live-dolmetscher-web
cd live-dolmetscher-web
python3 -m http.server 8080
```

Then open `http://localhost:8080` in the browser. For permanent operation, we recommend
Docker Compose or a reverse proxy with SPA fallback. The backend must also be
running and accessible.

### Using the PWA-ZIP

The release archive `live-dolmetscher-pwa.zip` also contains a `README.md`.
Again, do not open `index.html` via `file://`, but serve it over HTTP:

```sh
unzip live-dolmetscher-pwa.zip -d live-dolmetscher-pwa
cd live-dolmetscher-pwa
python3 -m http.server 8080
```

Then open `http://localhost:8080`. For installation as a PWA, HTTPS or
`localhost`/`127.0.0.1` is required. The backend must also be running and
accessible.

### Native Backend Installation

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt

# Additionally for local transcription and translation engines:
python -m pip install --extra-index-url https://download.pytorch.org/whl/cpu \
  -r backend/requirements-engines.txt

python -m backend
```

The service listens to `http://127.0.0.1:8000` by default. Settings are stored by default
in `~/.config/live-dolmetscher/settings.json`. The old `live_dolmetscher*.`py`-CLI entry points remain available as a compatibility interface.

### Frontend development

```sh
cd frontend
npm ci
npm run dev
```

The backend address can be set in the settings or at build time via
`VITE_API_URL`. For web and mobile builds, the backend must be reachable;
local models run on the backend system, not automatically in the browser or
on the phone.

### Electron desktop application

```sh
cd frontend
npm run dev:electron # Development with backend sidecar
npm run build:electron # Runnable packager folder
npm run build:electron:linux # Linux AppImage with desktop integration
```

The outputs are in `frontend/dist/electron/`. For a packaged desktop build,
the backend sidecar binary can be provided via `LIVE_DOLMETSCHER_BACKEND`. The
Linux AppImage build includes a desktop entry, an icon, and a Wayland-compatible
app ID; the normal packager build does not install a GNOME/Wayland launcher entry.

### Mobile builds

```sh
cd frontend
npm run build:capacitor:android
npm run build:capacitor:ios
```

Android builds require Java 21 and `ANDROID_HOME`, for example:

```sh
JAVA_HOME=/path/to/jdk-21 ANDROID_HOME=/path/to/android-sdk \
  npm run build:capacitor:android
```

iOS builds require macOS and Xcode.

### First run

1. Start the backend and frontend.
2. Select the audio source and the transcription and translation engine in
   the settings.
3. For **Browser microphone (stream)**, allow microphone access in the browser.
4. Click **Start** and begin the conversation.

For **PyAudio (backend)** or **ALSA (backend)**, the native audio input device
of the backend system is used instead.

## Development and verification

```sh
# Backend tests
python -m unittest discover -s backend/tests -v

# Frontend
cd frontend
npm run typecheck
npm run build
npm run build:pwa
npm run build:electron

# Docker configuration check
cd ..
docker compose config
```

For a comparison of local engines:

```sh
python -m backend.benchmark --engine argos
python -m backend.benchmark --engine opus-mt
```

The project structure is:

```text
backend/ FastAPI, Audio, STT, Translation and tests
frontend/ Quasar/Vue interface, PWA, Electron and Capacitor
docs/ Measurement concept and release overview
.forgejo/workflows/ Forgejo Actions workflows
Dockerfile.backend Backend image
Dockerfile.frontend Frontend image
docker-compose.yaml Web/PWA deployment
```

## API Endpoints (selection)

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Check backend and audio status |
| `GET /api/settings` | Load public settings |
| `PUT /api/settings` | Save settings |
| `POST /api/translate` | Translate manual text |
| `GET /api/devices` | List native audio devices |
| `GET /api/openrouter/models` | Load OpenRouter STT models |
| `GET /api/test-measurements` | Filter and retrieve measurement data |
| `DELETE /api/test-measurements` | Reset measurement data |
| `WS /ws/audio` | Audio stream and live events |

## Environment Variables and Configuration

The following variables are used for Docker Compose, the backend process or the
respective build tools. Settings that can be changed in the interface are also
stored in the settings file; UI preferences like theme, transcript colours and font
size are only stored locally in the browser/Electron via `localStorage`.

| Variable | Default / Usage |
| --- | --- |
| `DEEPL_API_KEY` | Optional; API key for DeepL |
| `SUPERTEXT_API_KEY` | Optional; API key for Supertext |
| `OPENROUTER_API_KEY` | Optional; API key for OpenRouter STT |
| `WEB_BIND` | `127.0.0.1`; Bind address of the frontend container |
| `WEB_PORT` | `8080`; Host port of the frontend |
| `BACKEND_BIND` | `127.0.0.1`; Bind address of the backend container |
| `BACKEND_PORT` | `8000`; Host port of the backend |
| `INSTALL_ENGINES` | `1`; with `0` only cloud APIs in the backend image |
| `WEB_MODE` | `spa` or `pwa`; Frontend build for Docker |
| `LIVE_DOLMETSCHER_CONFIG` | Optional complete path to the settings JSON file |
| `LIVE_DOLMETSCHER_CONFIG_DIR` | `/config` in Docker; directory of the settings file |
| `LIVE_DOLMETSCHER_MODEL_CACHE` | `/models` in Docker; cache for local models |
| `LIVE_DOLMETSCHER_LOG_PATH` | `/logs/protokoll.txt` in Docker; log file |
| `LIVE_DOLMETSCHER_DB_PATH` | `/data/test-measurements.db` in Docker; SQLite measurement data |
| `LIVE_DOLMETSCHER_BACKEND` | Optional; Electron backend sidecar |
| `LIVE_DOLMETSCHER_REPO_ROOT` | Optional; Repository root for Electron development |
| `VITE_API_URL` | Optional; Backend URL during frontend build |

Default paths outside of Docker:

– Settings: `~/.config/live-dolmetscher/settings.json`
– Measurement data: `~/.local/share/live-dolmetscher/test-measurements.db`
– Log file: `protokoll.txt` in the configured working directory

**Security:** Never commit `.env` files or real API keys. The API does not
return keys in the public settings payload; configured keys are only
displayed as flags. Empty password fields in settings retain the stored key.

## Features and Functionality

### Audio and Transcription

– **Browser microphone (`stream`):** PCM16 mono audio at 16 kHz over WebSocket.
– **Native audio inputs:** PyAudio and ALSA are handled by the backend.
– **Local STT:** RealtimeSTT with faster-whisper; model name or model path is
  freely configurable.
– **OpenRouter STT:** Final transcription via the OpenRouter audio API; the
  key is used server-side and not returned to the frontend.
– **Live preview:** Interim real-time STT results are separated from the final
  transcription; live preview is disabled for OpenRouter STT.
– **Server states:** including `listening`, `recording`, `transcribing`,
  `inactive` and `stopped`.

### Translation and Language Modes

– **Argos:** Local DE↔EN↔FR pivot translation.
– **OPUS-MT:** Direct models for German and French.
– **DeepL and Supertext:** Cloud translation with optional API key.
– **No translator:** Display transcription without automatic translation.
– **Automatic language mode:** STT and source language automatically detect the
  language; the target language can be changed during the conversation.
– **Manual language mode:** Fixed language pair with switchable direction for
  new segments, without overwriting the stored configuration.
– **23 language codes:** The selection is limited to the range supported by
  Qwen3-ASR and Supertext; actual translation depends additionally on the
  chosen engine.

### UI and Conversation History

– Responsive Quasar/Vue interface for web, PWA, desktop and mobile.
– Conversation history with original text and translation as separate blocks.
– Manual text translation via `POST /api/translate`.
– Transcript colours, translation visibility and font size from 12-32 px.
– Fullscreen view and jump to the latest message.
– Backend and server status directly in the main view.
– Yes/No dialog when leaving settings with unsaved changes.
– When changing audio/Whisper settings during a running session
  the recorder is restarted via the existing WebSocket `start` control.

### Test mode and benchmarks

The test mode measures per segment:

– Recording start to final transcription,
– Transcription to translation,
– Recording start to finished translation.

The measurements are stored in SQLite. The **Test results** page provides
filtering by engine, model, compute device/type, date range, text search and
maximum total time, as well as a sortable, draggable table.
Filters and column widths are stored locally; benchmark values include
count, average, p95, minimum and maximum. Details see
[Measurement concept](docs/measurement-concept.md).

### Deployment and API

– SPA, PWA, Docker, Electron and Capacitor builds.
– WebSocket endpoint `/ws/audio` for audio control and events.
– HTTP endpoints for Health, Settings, Translation, Devices, OpenRouter models
  and test measurements.
– Docker volumes for models, configuration, logs and measurement data.
– MIT-licensed project; details in [`LICENSE`](LICENSE).
