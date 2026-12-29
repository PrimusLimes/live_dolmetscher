"""SQLite storage for latency test measurements."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any


def default_database_path() -> Path:
    return Path(
        os.environ.get(
            "LIVE_DOLMETSCHER_DB_PATH",
            str(Path.home() / ".local" / "share" / "live-dolmetscher" / "test-measurements.db"),
        )
    ).expanduser()


class MeasurementStore:
    """Thread-safe, small SQLite store for test-mode measurements."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_database_path()
        self._lock = threading.RLock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as connection:
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS test_measurements (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        created_at TEXT NOT NULL,
                        text TEXT NOT NULL,
                        translation TEXT NOT NULL,
                        source_lang TEXT NOT NULL,
                        target_lang TEXT NOT NULL,
                        recording_start TEXT,
                        transcription TEXT NOT NULL,
                        translation_end TEXT NOT NULL,
                        transcription_duration_ms REAL,
                        translation_duration_ms REAL NOT NULL,
                        total_duration_ms REAL,
                        model TEXT NOT NULL,
                        compute_device TEXT NOT NULL,
                        compute_type TEXT NOT NULL,
                        language TEXT NOT NULL,
                        silence_duration REAL NOT NULL,
                        translation_engine TEXT NOT NULL,
                        settings_json TEXT NOT NULL
                    );
                    """
                )

    def save(self, event: dict[str, Any], settings: dict[str, Any]) -> int:
        timing = event.get("timing") or {}
        created_at = event.get("timestamp") or datetime.now().isoformat(timespec="milliseconds")
        values = (
            created_at,
            event["text"],
            event.get("translation", ""),
            event["source_lang"],
            event["target_lang"],
            timing.get("recording_start"),
            timing.get("transcription") or created_at,
            timing.get("translation_end") or created_at,
            timing.get("transcription_duration_ms"),
            timing.get("translation_duration_ms", 0.0),
            timing.get("total_duration_ms"),
            (
                settings.get("openrouter_model", "")
                if settings.get("stt_engine") == "openrouter"
                else settings.get("model", "")
            ),
            settings.get("compute_device", ""),
            settings.get("compute_type", ""),
            settings.get("language", ""),
            float(settings.get("silence_duration", 0.3)),
            settings.get("translation_engine", ""),
            json.dumps(settings, ensure_ascii=False),
        )
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO test_measurements (
                    created_at, text, translation, source_lang, target_lang,
                    recording_start, transcription, translation_end,
                    transcription_duration_ms, translation_duration_ms, total_duration_ms,
                    model, compute_device, compute_type, language, silence_duration,
                    translation_engine, settings_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                values,
            )
            return int(cursor.lastrowid)

    def list(self, limit: int = 100, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 1000))
        filters = filters or {}
        where: list[str] = []
        params: list[Any] = []

        def add_filter(condition: str, value: Any) -> None:
            where.append(condition)
            params.append(value)

        engine = filters.get("engine")
        if engine:
            add_filter("translation_engine = ?", engine)

        model = filters.get("model")
        if model:
            add_filter("model = ?", model)

        compute_device = filters.get("compute_device")
        if compute_device:
            add_filter("compute_device = ?", compute_device)

        compute_type = filters.get("compute_type")
        if compute_type:
            add_filter("compute_type = ?", compute_type)

        since = filters.get("since")
        if since:
            add_filter("created_at >= ?", since)

        until = filters.get("until")
        if until:
            add_filter("created_at <= ?", until)

        max_total_ms = filters.get("max_total_ms")
        if isinstance(max_total_ms, (int, float)) and max_total_ms >= 0:
            add_filter("total_duration_ms <= ?", float(max_total_ms))

        text_query = filters.get("text_query")
        if text_query:
            escaped = str(text_query).strip()
            if escaped:
                escaped = escaped.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                pattern = f"%{escaped}%"
                where.append("(text LIKE ? ESCAPE '\\' OR translation LIKE ? ESCAPE '\\')")
                params.extend([pattern, pattern])

        query = "SELECT * FROM test_measurements"
        if where:
            query += " WHERE " + " AND ".join(where)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)

        with self._lock, self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                item["settings"] = json.loads(item.pop("settings_json"))
            except (TypeError, json.JSONDecodeError):
                item["settings"] = {}
                item.pop("settings_json", None)
            result.append(item)
        return result

    def models(self) -> list[dict[str, str]]:
        """Return each model once, including the STT engine for its label."""

        found: dict[str, dict[str, str]] = {}
        with self._lock, self._connect() as connection:
            rows = connection.execute("SELECT model, settings_json FROM test_measurements").fetchall()
        for row in rows:
            model = row["model"]
            if not model:
                continue
            try:
                settings = json.loads(row["settings_json"] or "{}")
            except (TypeError, json.JSONDecodeError):
                settings = {}
            if not isinstance(settings, dict):
                settings = {}
            engine = settings.get("stt_engine", "local")
            if engine not in {"local", "openrouter"}:
                engine = "local"
            current = found.get(model)
            # If an ID occurs in both engines, keep one option and prefer the
            # explicit local label over an ambiguous remote-only label.
            if current is None or (engine == "local" and current["stt_engine"] != "local"):
                found[model] = {"model": model, "stt_engine": engine}
        return sorted(found.values(), key=lambda item: item["model"].casefold())

    def clear(self) -> int:
        with self._lock, self._connect() as connection:
            cursor = connection.execute("DELETE FROM test_measurements")
            return cursor.rowcount
