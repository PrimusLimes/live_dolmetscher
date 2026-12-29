# Releases und Builds

Die offiziellen Downloads werden über die **Forgejo Releases** des Repositories
bereitgestellt:

**[Zu den Forgejo Releases und Builds](https://git.marcelth.ch/thm/live_dolmetscher/releases)**

## Release-Artefakte

Der Workflow [`.forgejo/workflows/release.yml`](../.forgejo/workflows/release.yml)
wird bei jedem Push eines Tags im Format `v*` ausgeführt. Nach erfolgreichem
Backend-Test und Frontend-Build werden folgende Dateien als Release/Assets
hochgeladen:

| Datei | Inhalt | Verwendung |
| --- | --- | --- |
| `live-dolmetscher-web.zip` | Statische SPA-Anwendung | Über einen Webserver oder Reverse Proxy bereitstellen |
| `live-dolmetscher-pwa.zip` | PWA mit Service Worker | Als installierbare Web-Anwendung bereitstellen |
| `live-dolmetscher-linux-x64.AppImage` | Electron-Desktopanwendung für Linux x64 | Direkt ausführen oder als AppImage installieren |
| `SHA256SUMS` | SHA-256-Prüfsummen der drei Builds | Downloads integritätsprüfen |

Die Releases werden erst nach dem Push eines Tags und einem erfolgreichen
Forgejo-Actions-Lauf veröffentlicht. Die verlinkte Seite zeigt die jeweils
verfügbaren Versionen und deren Downloads.

## Lokaler Release-Build

Voraussetzungen sind Node.js 24 oder neuer und ein Forgejo-Runner mit dem Label
`docker`. Für einen lokalen Build ohne Veröffentlichung:

```sh
cd frontend
npm ci
npm ci --prefix src-electron
npm run typecheck
npm run build
npm run build:pwa
npm run build:electron:linux
```

Die Build-Ausgaben liegen unter `frontend/dist/`:

- `spa/` für die Web-Anwendung,
- `pwa/` für die Progressive Web App,
- `electron/Packaged/` für die Desktopanwendung.

## Release veröffentlichen

```sh
git tag v1.0.0
git push origin v1.0.0
```

Der Forgejo-Runner muss Actions ausführen können. Für den Release-Upload wird in
Forgejo unter **Settings → Authorized Integrations** eine Integration vom Typ
**Forgejo Actions (Local)** benötigt:

- **Source Repository:** `thm/live_dolmetscher`
- **Workflow-Datei:** `release.yml`
- **Git-Referenz:** `refs/tags/v*`
- **Event:** `push`
- **Capabilities:** `write:repository`

Nach dem Speichern die erzeugte **Audience** kopieren und unter
**Repository → Settings → Actions → Variables** als Variable `RELEASE_AUDIENCE`
hinterlegen. Die Audience ist nicht geheim. Der Workflow aktiviert OIDC und ruft
damit ein kurzlebiges JWT ab; es werden keine langlebigen persönlichen Tokens im
Repository gespeichert. Nach dem Lauf sind die Builds unter **Releases** im
Repository verfügbar.

Für Windows- und macOS-Builds werden zusätzliche plattformspezifische Runner
beziehungsweise Build-Jobs benötigt. Sie sind in dieser ersten Release-Pipeline
bewusst nicht enthalten.
