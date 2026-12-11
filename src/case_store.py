"""Per-case SQLite storage: runs, structured results, evidence and notes.

The database is the source of truth for structured investigation data.  Panel
markdown and the final report are rendered from it; the markdown files written
next to the database remain a human/git friendly export.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

from loguru import logger

SCHEMA_VERSION = 2
DATABASE_NAME = "case.db"


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _json(value) -> str:
    return json.dumps(
        value if value is not None else {}, ensure_ascii=False, default=str
    )


def _loads(value: str | None, default):
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _fts_query(text: str) -> str:
    tokens = re.findall(r"[\w@./:-]+", str(text or ""), flags=re.UNICODE)
    if not tokens:
        return ""
    return " ".join(f'"{token}"' for token in tokens[:24])


class CaseStore:
    """SQLite-backed case repository.

    The connection is deliberately short-lived from the GUI's point of view;
    WAL mode and a busy timeout make concurrent reads from the MCP process
    safe, while every write is wrapped in its own transaction.
    """

    def __init__(self, case_dir: str | Path):
        self.case_dir = Path(case_dir).expanduser().resolve()
        self.case_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.case_dir / DATABASE_NAME
        self._closed = False
        self._conn = sqlite3.connect(self.path, timeout=15)
        self._conn.row_factory = sqlite3.Row
        try:
            self._configure()
            self._migrate()
        except Exception:
            self._conn.close()
            self._closed = True
            raise

    # --------------------------------------------------------------- lifecycle

    def _configure(self) -> None:
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA busy_timeout=15000")

    def _migrate(self) -> None:
        version = self._conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError(
                f"Case database schema {version} is newer than supported "
                f"version {SCHEMA_VERSION}"
            )
        if version == 0:
            with self._conn:
                self._conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS runs (
                        id TEXT PRIMARY KEY,
                        module TEXT NOT NULL,
                        target TEXT NOT NULL,
                        params_json TEXT,
                        started_at TEXT NOT NULL,
                        finished_at TEXT,
                        status TEXT DEFAULT 'running',
                        app_version TEXT
                    );

                    CREATE TABLE IF NOT EXISTS results (
                        id TEXT PRIMARY KEY,
                        run_id TEXT REFERENCES runs(id) ON DELETE CASCADE,
                        kind TEXT NOT NULL,
                        entity_type TEXT,
                        entity_value TEXT,
                        data_json TEXT NOT NULL,
                        markdown TEXT,
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_results_entity
                        ON results(entity_type, entity_value);
                    CREATE INDEX IF NOT EXISTS idx_results_run
                        ON results(run_id);

                    CREATE VIRTUAL TABLE IF NOT EXISTS results_fts
                        USING fts5(result_id UNINDEXED, markdown);

                    CREATE TABLE IF NOT EXISTS evidence (
                        sha256 TEXT PRIMARY KEY,
                        rel_path TEXT NOT NULL,
                        original_name TEXT,
                        source_url TEXT,
                        mime TEXT,
                        size INTEGER,
                        added_at TEXT
                    );

                    CREATE TABLE IF NOT EXISTS notes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        text TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ts TEXT NOT NULL,
                        kind TEXT NOT NULL,
                        payload_json TEXT
                    );
                    """
                )
                self._conn.execute("PRAGMA user_version=1")
            version = 1
        if version == 1:
            with self._conn:
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS evidence_sources (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        sha256 TEXT NOT NULL REFERENCES evidence(sha256)
                            ON DELETE CASCADE,
                        original_name TEXT,
                        source_url TEXT,
                        mime TEXT,
                        collector TEXT NOT NULL DEFAULT '',
                        added_at TEXT NOT NULL
                    )
                    """
                )
                self._conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_evidence_sources_hash
                    ON evidence_sources(sha256, id)
                    """
                )
                self._conn.execute(
                    """
                    INSERT INTO evidence_sources(
                        sha256, original_name, source_url, mime, collector, added_at
                    )
                    SELECT sha256, original_name, source_url, mime, '',
                           COALESCE(added_at, '')
                    FROM evidence
                    WHERE NOT EXISTS (
                        SELECT 1 FROM evidence_sources s
                        WHERE s.sha256 = evidence.sha256
                    )
                    """
                )
                self._conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._conn.close()
        finally:
            self._closed = True

    def checkpoint(self) -> None:
        try:
            self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            logger.debug("Could not checkpoint case database", exc_info=True)

    def backup_to(self, destination: str | Path) -> None:
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        backup = sqlite3.connect(destination)
        try:
            self._conn.backup(backup)
        finally:
            backup.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    # ---------------------------------------------------------------- writing

    def _upsert_fts(self, result_id: str, markdown: str) -> None:
        self._conn.execute("DELETE FROM results_fts WHERE result_id = ?", (result_id,))
        self._conn.execute(
            "INSERT INTO results_fts(result_id, markdown) VALUES (?, ?)",
            (result_id, markdown or ""),
        )

    def record_result(
        self,
        module: str,
        target: str,
        payload=None,
        *,
        markdown: str = "",
        kind: str = "result",
        entity_type: str | None = None,
        entity_value: str | None = None,
        params=None,
        started_at: str | None = None,
        finished_at: str | None = None,
        status: str = "completed",
        app_version: str = "",
        run_id: str | None = None,
        result_id: str | None = None,
    ) -> str:
        """Insert one run and its result. Returns the result id."""
        run_id = run_id or uuid.uuid4().hex
        result_id = result_id or uuid.uuid4().hex
        started = started_at or utc_now()
        finished = finished_at or utc_now()
        data_json = _json(payload)
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO runs(
                    id, module, target, params_json, started_at, finished_at,
                    status, app_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    module=excluded.module,
                    target=excluded.target,
                    params_json=excluded.params_json,
                    finished_at=excluded.finished_at,
                    status=excluded.status,
                    app_version=excluded.app_version
                """,
                (
                    run_id,
                    str(module or "unknown"),
                    str(target or ""),
                    _json(params or {}),
                    started,
                    finished,
                    str(status or "completed"),
                    str(app_version or ""),
                ),
            )
            self._conn.execute(
                """
                INSERT INTO results(
                    id, run_id, kind, entity_type, entity_value,
                    data_json, markdown, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    run_id=excluded.run_id,
                    kind=excluded.kind,
                    entity_type=excluded.entity_type,
                    entity_value=excluded.entity_value,
                    data_json=excluded.data_json,
                    markdown=excluded.markdown,
                    created_at=excluded.created_at
                """,
                (
                    result_id,
                    run_id,
                    str(kind or "result"),
                    entity_type or None,
                    entity_value or None,
                    data_json,
                    markdown or "",
                    finished,
                ),
            )
            self._upsert_fts(result_id, markdown or "")
        return result_id

    def record_panel(
        self,
        widget: str,
        category: str,
        markdown: str,
        *,
        file_path: str = "",
        app_version: str = "",
    ) -> str:
        """Upsert the rendered text of one GUI panel.

        The panel adapters keep working while controllers are migrated to the
        structured result bus; one row per panel avoids duplicate report data.
        """
        widget = str(widget or "").strip()
        if not widget:
            raise ValueError("widget is required")
        key = f"panel:{widget}"
        payload = {
            "widget": widget,
            "category": str(category or ""),
            "file": str(file_path or ""),
        }
        return self.record_result(
            f"panel.{widget}",
            widget,
            payload,
            markdown=markdown,
            kind="panel_text",
            params={"category": category},
            status="completed",
            app_version=app_version,
            run_id=key,
            result_id=key,
        )

    def add_note(self, text: str) -> int:
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO notes(text, created_at) VALUES (?, ?)",
                (str(text or ""), utc_now()),
            )
        return int(cursor.lastrowid)

    def list_notes(self, limit: int = 100, offset: int = 0) -> list[dict]:
        return self._rows(
            """
            SELECT id, text, created_at
            FROM notes
            ORDER BY created_at DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (max(0, int(limit)), max(0, int(offset))),
        )

    def add_event(self, kind: str, payload=None) -> int:
        with self._conn:
            cursor = self._conn.execute(
                "INSERT INTO events(ts, kind, payload_json) VALUES (?, ?, ?)",
                (utc_now(), str(kind or "event"), _json(payload or {})),
            )
        return int(cursor.lastrowid)

    def add_evidence(
        self,
        source: str | Path,
        *,
        original_name: str = "",
        source_url: str = "",
        mime: str = "",
        collector: str = "",
    ) -> dict:
        """Copy a file into ``files/`` by content hash and return its record."""
        source = Path(source).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        files_dir = self.case_dir / "files"
        files_dir.mkdir(parents=True, exist_ok=True)
        case_root = self.case_dir.resolve()
        if not files_dir.resolve().is_relative_to(case_root):
            raise ValueError("Evidence directory is outside the case")

        fd, staging_name = tempfile.mkstemp(dir=files_dir, prefix=".evidence-")
        staging = Path(staging_name)
        digest = hashlib.sha256()
        size = 0
        try:
            with os.fdopen(fd, "wb") as target_stream:
                with source.open("rb") as source_stream:
                    for chunk in iter(lambda: source_stream.read(1024 * 1024), b""):
                        digest.update(chunk)
                        size += len(chunk)
                        target_stream.write(chunk)
                target_stream.flush()
                os.fsync(target_stream.fileno())

            sha256 = digest.hexdigest()
            rel_path = Path("files") / sha256[:2] / sha256
            target = self.case_dir / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            resolved_parent = target.parent.resolve()
            if not resolved_parent.is_relative_to(case_root):
                raise ValueError("Evidence target is outside the case")
            if target.is_symlink():
                raise ValueError("Evidence target must not be a symlink")
            if target.exists():
                existing_digest = hashlib.sha256()
                with target.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        existing_digest.update(chunk)
                if existing_digest.hexdigest() != sha256:
                    raise OSError("Content-addressed evidence file is corrupted")
                staging.unlink()
            else:
                os.replace(staging, target)

            timestamp = utc_now()
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO evidence(
                        sha256, rel_path, original_name, source_url, mime, size,
                        added_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(sha256) DO UPDATE SET
                        rel_path=excluded.rel_path,
                        size=excluded.size
                    """,
                    (
                        sha256,
                        rel_path.as_posix(),
                        original_name or source.name,
                        source_url or "",
                        mime or "",
                        size,
                        timestamp,
                    ),
                )
                source_cursor = self._conn.execute(
                    """
                    INSERT INTO evidence_sources(
                        sha256, original_name, source_url, mime, collector, added_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sha256,
                        original_name or source.name,
                        source_url or "",
                        mime or "",
                        collector or "",
                        timestamp,
                    ),
                )
                source_id = int(source_cursor.lastrowid)
        finally:
            if staging.exists():
                staging.unlink()
        return {
            "sha256": sha256,
            "rel_path": rel_path.as_posix(),
            "path": str(target),
            "size": size,
            "source_id": source_id,
        }

    def evidence_sources(self, sha256: str) -> list[dict]:
        return self._rows(
            """
            SELECT id, sha256, original_name, source_url, mime, collector, added_at
            FROM evidence_sources
            WHERE sha256 = ?
            ORDER BY id
            """,
            (sha256,),
        )

    def import_legacy_tree(self, *, limit: int = 5000) -> int:
        """Import markdown files written before the SQLite store existed."""
        imported = 0
        for path in sorted(self.case_dir.rglob("*.md")):
            if imported >= limit:
                break
            if not path.is_file() or path.is_symlink():
                continue
            rel = path.relative_to(self.case_dir).as_posix()
            if rel.startswith("files/"):
                continue
            try:
                markdown = path.read_text(encoding="utf-8")
            except OSError:
                continue
            category = Path(rel).parts[0] if len(Path(rel).parts) > 1 else "legacy"
            digest = hashlib.sha256(rel.encode("utf-8")).hexdigest()
            self.record_result(
                f"legacy.{category}",
                rel,
                {"path": rel, "category": category},
                markdown=markdown,
                kind="legacy_markdown",
                params={"source": "legacy_markdown"},
                status="imported",
                run_id=f"legacy:{digest}",
                result_id=f"legacy:{digest}",
            )
            imported += 1
        return imported

    # ----------------------------------------------------------------- reading

    def _rows(self, sql: str, args=()) -> list[dict]:
        return [dict(row) for row in self._conn.execute(sql, args).fetchall()]

    def panel_markdown(self, widget: str) -> str:
        row = self._conn.execute(
            "SELECT markdown FROM results WHERE id = ?", (f"panel:{widget}",)
        ).fetchone()
        return str(row["markdown"] or "") if row else ""

    def panel_state(self) -> dict[str, dict]:
        rows = self._rows(
            """
            SELECT r.id, r.data_json, r.markdown
            FROM results r
            WHERE r.kind = 'panel_text'
            """
        )
        state = {}
        for row in rows:
            payload = _loads(row.get("data_json"), {})
            widget = str(payload.get("widget") or row["id"].removeprefix("panel:"))
            state[widget] = {
                "markdown": row.get("markdown") or "",
                "file": str(payload.get("file") or ""),
                "category": str(payload.get("category") or ""),
            }
        return state

    def recent_results(self, limit: int = 100, offset: int = 0) -> list[dict]:
        return self._rows(
            """
            SELECT r.id, r.run_id, r.kind, r.entity_type, r.entity_value,
                   r.data_json, r.markdown, r.created_at,
                   runs.module, runs.target, runs.status
            FROM results r
            LEFT JOIN runs ON runs.id = r.run_id
            ORDER BY r.created_at DESC, r.id DESC
            LIMIT ?
            OFFSET ?
            """,
            (max(0, int(limit)), max(0, int(offset))),
        )

    def results_for_entity(
        self, entity_type: str, entity_value: str, limit: int = 200
    ) -> list[dict]:
        return self._rows(
            """
            SELECT r.*, runs.module, runs.target
            FROM results r
            LEFT JOIN runs ON runs.id = r.run_id
            WHERE r.entity_type = ? AND r.entity_value = ?
            ORDER BY r.created_at DESC
            LIMIT ?
            """,
            (entity_type, entity_value, max(0, int(limit))),
        )

    def report_rows(self) -> list[dict]:
        return self._rows(
            """
            SELECT r.id, r.kind, r.markdown, r.data_json, r.created_at,
                   runs.module, runs.target, runs.params_json
            FROM results r
            LEFT JOIN runs ON runs.id = r.run_id
            WHERE r.markdown IS NOT NULL AND r.markdown != ''
            ORDER BY r.created_at ASC
            """
        )

    def search(self, query: str, limit: int = 50) -> list[dict]:
        limit = max(1, min(500, int(limit)))
        match = _fts_query(query)
        if match:
            try:
                fts_rows = self._rows(
                    """
                    SELECT r.id, r.run_id, r.kind, r.entity_type, r.entity_value,
                           r.data_json, r.markdown, r.created_at,
                           runs.module, runs.target, runs.status
                    FROM results_fts f
                    JOIN results r ON r.id = f.result_id
                    LEFT JOIN runs ON runs.id = r.run_id
                    WHERE results_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                    """,
                    (match, limit),
                )
            except sqlite3.Error:
                logger.debug("FTS query failed, falling back to LIKE", exc_info=True)
            else:
                pattern = f"%{query or ''}%"
                entity_rows = self._rows(
                    """
                    SELECT r.id, r.run_id, r.kind, r.entity_type, r.entity_value,
                           r.data_json, r.markdown, r.created_at,
                           runs.module, runs.target, runs.status
                    FROM results r
                    LEFT JOIN runs ON runs.id = r.run_id
                    WHERE r.entity_value LIKE ?
                    ORDER BY r.created_at DESC
                    LIMIT ?
                    """,
                    (pattern, limit),
                )
                merged = {row["id"]: row for row in entity_rows}
                for row in fts_rows:
                    merged.setdefault(row["id"], row)
                return list(merged.values())[:limit]
        pattern = f"%{query or ''}%"
        return self._rows(
            """
            SELECT r.id, r.run_id, r.kind, r.entity_type, r.entity_value,
                   r.data_json, r.markdown, r.created_at,
                   runs.module, runs.target, runs.status
            FROM results r
            LEFT JOIN runs ON runs.id = r.run_id
            WHERE r.markdown LIKE ? OR r.entity_value LIKE ?
            ORDER BY r.created_at DESC
            LIMIT ?
            """,
            (pattern, pattern, limit),
        )

    def timeline(self, limit: int = 200) -> list[dict]:
        runs = self._rows(
            """
            SELECT id, module, target, started_at, finished_at, status
            FROM runs ORDER BY started_at DESC LIMIT ?
            """,
            (max(0, int(limit)),),
        )
        events = self._rows(
            "SELECT ts, kind, payload_json FROM events ORDER BY ts DESC LIMIT ?",
            (max(0, int(limit)),),
        )
        notes = self._rows(
            """
            SELECT id, text, created_at
            FROM notes
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (max(0, int(limit)),),
        )
        entries = (
            [
                {
                    "ts": row["started_at"],
                    "kind": "run",
                    "module": row["module"],
                    "target": row["target"],
                    "status": row["status"],
                    "id": row["id"],
                }
                for row in runs
            ]
            + [
                {
                    "ts": row["ts"],
                    "kind": row["kind"],
                    "payload": _loads(row.get("payload_json"), {}),
                }
                for row in events
            ]
            + [
                {
                    "ts": row["created_at"],
                    "kind": "note",
                    "id": row["id"],
                    "payload": {"text": row["text"]},
                }
                for row in notes
            ]
        )
        entries.sort(key=lambda item: str(item.get("ts") or ""), reverse=True)
        return entries[: max(0, int(limit))]

    def stats(self) -> dict:
        def count(table: str) -> int:
            return int(
                self._conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            )

        return {
            "runs": count("runs"),
            "results": count("results"),
            "evidence": count("evidence"),
            "evidence_sources": count("evidence_sources"),
            "notes": count("notes"),
            "events": count("events"),
            "path": str(self.path),
        }
