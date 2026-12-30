# Live Dolmetscher – Web-Build

Dieser Ordner enthält den statischen Web-Build von Live Dolmetscher.

**Wichtig:** Öffne `index.html` nicht direkt per `file://` im Browser. Brave und
andere Browser blockieren dann die Skripte mit einem CORS-Fehler und dem Ursprung
`null`. Der Build muss über HTTP oder HTTPS bereitgestellt werden.

## Schnellstart

Nach dem Entpacken des Archivs im Terminal im entpackten Verzeichnis ausführen:

```sh
python3 -m http.server 8080
```

Anschließend im Browser öffnen:

```text
http://localhost:8080
```

Alternativ kann ein anderer Port verwendet werden, beispielsweise `8081`.

## Produktion

Für einen dauerhaften Betrieb wird ein Webserver oder Reverse Proxy empfohlen.
Die SPA benötigt für Unterseiten einen Fallback auf `index.html`, beispielsweise:

```nginx
location / {
    try_files $uri $uri/ /index.html;
}
```

Die einfachste Möglichkeit ist das mitgelieferte Docker-Compose-Setup des
Repositories:

```sh
docker compose up --build
```

Danach ist die Anwendung unter `http://localhost:8080` erreichbar.

## Backend

Für Transkription und Übersetzung muss das Python-Backend laufen und vom
Frontend erreichbar sein. Standardmäßig wird `http://127.0.0.1:8000` verwendet.
Die Backend-Adresse kann in den Einstellungen der Anwendung geändert werden.

## Browser-Mikrofon

Für das Browser-Mikrofon wird ein sicherer Kontext benötigt: `localhost`,
`127.0.0.1` oder HTTPS. Ein Aufruf über `http://<IP>:8080` reicht für
`getUserMedia` nicht aus.
