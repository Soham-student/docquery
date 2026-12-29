"""SQLite records for collections and documents. Passages live in Qdrant."""

import json
import sqlite3
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS collections (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'indexing',
    error TEXT,
    progress TEXT,
    passages INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (collection_id, sha256)
);
CREATE TABLE IF NOT EXISTS usage (
    day TEXT PRIMARY KEY,
    requests INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS exchanges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    sources TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def today() -> str:
    return datetime.now(UTC).date().isoformat()


class Database:
    def __init__(self, path: Path):
        self.path = path
        with closing(self._connect()) as db:
            db.executescript(SCHEMA)
            if "progress" not in {
                row["name"] for row in db.execute("PRAGMA table_info(documents)")
            }:
                db.execute("ALTER TABLE documents ADD COLUMN progress TEXT")
        # Indexing runs in this process, so anything unfinished was cut off by a restart.
        self._run(
            "UPDATE documents SET status = 'failed', progress = NULL, error = ? WHERE status = 'indexing'",
            "Indexing was interrupted. Delete this file and upload it again.",
        )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def _run(self, sql: str, *params) -> int:
        with closing(self._connect()) as db, db:
            return db.execute(sql, params).rowcount

    def _all(self, sql: str, *params) -> list[dict]:
        with closing(self._connect()) as db:
            return [dict(row) for row in db.execute(sql, params)]

    def use_request(self, limit: int) -> bool:
        """Count one request to the answer model. False means today's limit is used up."""
        day = today()
        self._run("INSERT OR IGNORE INTO usage (day, requests) VALUES (?, 0)", day)
        return 0 < self._run(
            "UPDATE usage SET requests = requests + 1 WHERE day = ? AND requests < ?",
            day,
            limit,
        )

    def collections(self) -> list[dict]:
        return self._all("SELECT * FROM collections ORDER BY created_at, rowid")

    def collection(self, collection_id: str) -> dict | None:
        return next(
            iter(self._all("SELECT * FROM collections WHERE id = ?", collection_id)),
            None,
        )

    def add_collection(self, name: str) -> dict:
        collection_id = str(uuid.uuid4())
        self._run(
            "INSERT INTO collections (id, name) VALUES (?, ?)", collection_id, name
        )
        return self.collection(collection_id)

    def delete_collection(self, collection_id: str) -> None:
        self._run("DELETE FROM collections WHERE id = ?", collection_id)

    def documents(self, collection_id: str) -> list[dict]:
        return self._all(
            "SELECT * FROM documents WHERE collection_id = ? ORDER BY created_at, rowid",
            collection_id,
        )

    def all_documents(self) -> list[dict]:
        return self._all("SELECT * FROM documents ORDER BY created_at, rowid")

    def document(self, document_id: str) -> dict | None:
        return next(
            iter(self._all("SELECT * FROM documents WHERE id = ?", document_id)), None
        )

    def add_document(
        self, document_id: str, collection_id: str, filename: str, sha256: str
    ) -> dict:
        """Raises sqlite3.IntegrityError when the collection already has this content."""
        self._run(
            "INSERT INTO documents (id, collection_id, filename, sha256) VALUES (?, ?, ?, ?)",
            document_id, collection_id, filename, sha256,
        )  # fmt: skip
        return self.document(document_id)

    def finish_document(
        self, document_id: str, *, passages: int = 0, error: str | None = None
    ) -> bool:
        """Record the outcome. False means the document was deleted meanwhile."""
        status = "failed" if error else "ready"
        return 0 < self._run(
            "UPDATE documents SET status = ?, error = ?, passages = ?, progress = NULL WHERE id = ?",
            status, error, passages, document_id,
        )  # fmt: skip

    def set_progress(self, document_id: str, progress: str) -> bool:
        """False means the document was deleted meanwhile."""
        return 0 < self._run(
            "UPDATE documents SET progress = ? WHERE id = ?", progress, document_id
        )

    def reopen_documents(self) -> list[dict]:
        """Mark every ready document as needing indexing again, and return them."""
        self._run("UPDATE documents SET status = 'indexing' WHERE status = 'ready'")
        return self._all(
            "SELECT * FROM documents WHERE status = 'indexing' ORDER BY created_at"
        )

    def delete_document(self, document_id: str) -> None:
        """Also removes the document's text from saved answers, keeping the answers."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT collection_id FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
            if row is None:
                return
            db.execute("DELETE FROM documents WHERE id = ?", (document_id,))
            saved = db.execute(
                "SELECT id, sources FROM exchanges WHERE collection_id = ?", (row[0],)
            ).fetchall()
            for exchange_id, sources in saved:
                if document_id in sources:
                    db.execute(
                        "UPDATE exchanges SET sources = ? WHERE id = ?",
                        (
                            json.dumps(_forget(json.loads(sources), {document_id})),
                            exchange_id,
                        ),
                    )

    def exchanges(self, collection_id: str) -> list[dict]:
        rows = self._all(
            "SELECT id, question, answer, sources FROM exchanges WHERE collection_id = ? ORDER BY id",
            collection_id,
        )
        return [{**row, "sources": json.loads(row["sources"])} for row in rows]

    def add_exchange(
        self, collection_id: str, question: str, answer: str, sources: list[dict]
    ) -> None:
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute(
                "SELECT 1 FROM collections WHERE id = ?", (collection_id,)
            ).fetchone():
                return  # deleted while the answer was being written
            kept = {
                row[0]
                for row in db.execute(
                    "SELECT id FROM documents WHERE collection_id = ?", (collection_id,)
                )
            }
            gone = {s["document_id"] for s in sources} - kept
            db.execute(
                "INSERT INTO exchanges (collection_id, question, answer, sources) VALUES (?, ?, ?, ?)",
                (collection_id, question, answer, json.dumps(_forget(sources, gone))),
            )

    def clear_exchanges(self, collection_id: str) -> None:
        self._run("DELETE FROM exchanges WHERE collection_id = ?", collection_id)


def _forget(sources: list[dict], document_ids: set[str]) -> list[dict]:
    return [
        {**s, "text": "", "document_id": None}
        if s["document_id"] in document_ids
        else s
        for s in sources
    ]
