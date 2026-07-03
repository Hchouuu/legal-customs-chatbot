from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import Iterable, List, Optional

from .config import DB_PATH


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_db():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS legal_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_code TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                effective_from TEXT,
                effective_to TEXT,
                replaces TEXT,
                replaced_by TEXT,
                status TEXT DEFAULT 'active',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS legal_sections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                section_type TEXT NOT NULL CHECK(section_type IN ('van_ban', 'dieu', 'khoan')),
                number TEXT,
                parent_dieu TEXT,
                heading TEXT,
                content TEXT NOT NULL,
                source_file TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY(document_id) REFERENCES legal_documents(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_sections_document
            ON legal_sections(document_id)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_documents_status
            ON legal_documents(status)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                citations_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_history_session
            ON chat_history(session_id)
            """
        )


def upsert_document(
    conn: sqlite3.Connection,
    *,
    doc_code: str,
    title: str,
    effective_from: Optional[str] = None,
    effective_to: Optional[str] = None,
    replaces: Optional[str] = None,
    replaced_by: Optional[str] = None,
    status: str = "active",
) -> int:
    conn.execute(
        """
        INSERT INTO legal_documents (
            doc_code, title, effective_from, effective_to, replaces, replaced_by, status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(doc_code) DO UPDATE SET
            title=excluded.title,
            effective_from=excluded.effective_from,
            effective_to=excluded.effective_to,
            replaces=excluded.replaces,
            replaced_by=excluded.replaced_by,
            status=excluded.status
        """,
        (doc_code, title, effective_from, effective_to, replaces, replaced_by, status),
    )
    row = conn.execute(
        "SELECT id FROM legal_documents WHERE doc_code = ?", (doc_code,)
    ).fetchone()
    return int(row["id"])


def get_document(conn: sqlite3.Connection, doc_code: str):
    return conn.execute(
        "SELECT id, doc_code, title, effective_from, effective_to, replaces, replaced_by, status "
        "FROM legal_documents WHERE doc_code = ?",
        (doc_code,),
    ).fetchone()


def set_document(
    conn: sqlite3.Connection,
    *,
    doc_code: str,
    effective_to: Optional[str] = None,
    status: Optional[str] = None,
    replaced_by: Optional[str] = None,
) -> None:
    sets = []
    params = []
    if effective_to is not None:
        sets.append("effective_to = ?")
        params.append(effective_to)
    if status is not None:
        sets.append("status = ?")
        params.append(status)
    if replaced_by is not None:
        sets.append("replaced_by = ?")
        params.append(replaced_by)
    if not sets:
        return

    params.append(doc_code)
    conn.execute(f"UPDATE legal_documents SET {', '.join(sets)} WHERE doc_code = ?", tuple(params))


def clear_sections(conn: sqlite3.Connection, document_id: int) -> None:
    conn.execute("DELETE FROM legal_sections WHERE document_id = ?", (document_id,))


def insert_sections(
    conn: sqlite3.Connection,
    document_id: int,
    sections: List[dict],
    source_file: str,
) -> None:
    for section in sections:
        conn.execute(
            """
            INSERT INTO legal_sections (
                document_id, section_type, number, parent_dieu, heading, content, source_file
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                document_id,
                section["section_type"],
                section.get("number"),
                section.get("parent_dieu"),
                section.get("heading"),
                section["content"],
                source_file,
            ),
        )


def add_conversation(
    conn: sqlite3.Connection,
    session_id: str,
    question: str,
    answer: str,
    citations: Iterable[dict],
) -> None:
    conn.execute(
        """
        INSERT INTO chat_history (session_id, question, answer, citations_json)
        VALUES (?, ?, ?, ?)
        """,
        (session_id, question, answer, json.dumps(list(citations), ensure_ascii=False)),
    )


def fetch_history(conn: sqlite3.Connection, session_id: str, limit: int = 20) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, question, answer, citations_json, created_at
        FROM chat_history
        WHERE session_id = ?
        ORDER BY id DESC
        LIMIT ?
        """,
        (session_id, limit),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "question": r["question"],
            "answer": r["answer"],
            "citations": json.loads(r["citations_json"]) if r["citations_json"] else [],
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def list_documents(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT d.*, COUNT(s.id) AS section_count
        FROM legal_documents d
        LEFT JOIN legal_sections s ON s.document_id = d.id
        GROUP BY d.id
        ORDER BY d.doc_code ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_sections_with_meta(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            s.id, s.section_type, s.number, s.parent_dieu, s.heading, s.content, s.source_file,
            d.doc_code, d.title, d.effective_from, d.effective_to, d.replaces, d.replaced_by, d.status
        FROM legal_sections s
        JOIN legal_documents d ON d.id = s.document_id
        ORDER BY d.doc_code, s.section_type, s.id
        """
    ).fetchall()
    return [dict(r) for r in rows]
