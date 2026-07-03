from __future__ import annotations

import re
import sqlite3
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from .config import SEARCH_INCLUDE_EXPIRED, SNIPPET_LENGTH


STATUS_ACTIVE = "active"
STATUS_SUPERSEDED = "superseded"
STATUS_EXPIRED = "expired"


def _normalize(text: str) -> str:
    text = (text or "").lower()
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[^\w0-9]+", " ", text)
    return text.strip()


def _tokens(text: str) -> list[str]:
    normalized = _normalize(text)
    return [t for t in normalized.split(" ") if len(t) >= 2]


def _as_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except Exception:
        return None


def _is_active(row: dict) -> bool:
    status = (row.get("status") or "").lower()
    if status == "replaced":
        return False

    eff_to = _as_date(row.get("effective_to"))
    if eff_to is None:
        return True
    return eff_to >= date.today()


def build_ref(row: dict) -> str:
    section_type = row.get("section_type")
    number = row.get("number") or "N/A"
    parent = row.get("parent_dieu")
    if section_type == "khoan" and parent:
        return f"Dieu {parent}, Khoan {number}"
    if section_type == "khoan":
        return f"Khoan {number}"
    if section_type == "dieu":
        return f"Dieu {number}"
    return row.get("heading") or "N/A"


def _citation(row: dict, score: float) -> dict:
    if _is_active(row):
        status = STATUS_ACTIVE if (row.get("status") or "").lower() != "replaced" else STATUS_SUPERSEDED
    else:
        status = STATUS_EXPIRED
    return {
        "doc_code": row["doc_code"],
        "title": row["title"],
        "section_type": row.get("section_type"),
        "section_number": row.get("number"),
        "section_label": build_ref(row),
        "effective_from": row.get("effective_from"),
        "effective_to": row.get("effective_to"),
        "status": status,
        "score": round(float(score), 4),
    }


@dataclass
class SearchResult:
    section: dict
    score: float
    snippet: str
    citation: dict


def _score(section_text: str, query_tokens: list[str], normalized_query: str) -> float:
    haystack = _normalize(section_text)
    if not haystack or not query_tokens:
        return 0.0

    hay_tokens = _tokens(section_text)
    s_counter = Counter(hay_tokens)
    q_counter = Counter(query_tokens)
    token_hit = 0.0
    for token, q_count in q_counter.items():
        token_hit += min(q_count, s_counter.get(token, 0))

    exact_hit = 2.0 if normalized_query in haystack else 0.0
    prefix_hit = 1.0 if normalized_query in haystack[:80] else 0.0
    doc_code_hit = 1.2 if any(token in s_counter for token in q_counter) else 0.0
    return (token_hit * 2.0) + exact_hit + prefix_hit + doc_code_hit


def search(
    conn: sqlite3.Connection,
    query: str,
    top_k: int = 5,
    min_score: float = 2.0,
) -> list[SearchResult]:
    rows = conn.execute(
        """
        SELECT
            s.section_type, s.number, s.parent_dieu, s.heading, s.content,
            d.doc_code, d.title, d.effective_from, d.effective_to, d.status
        FROM legal_sections s
        JOIN legal_documents d ON d.id = s.document_id
        """
    ).fetchall()

    query_tokens = _tokens(query)
    normalized_query = _normalize(query)
    results: list[SearchResult] = []

    for row_obj in rows:
        row = dict(row_obj)
        is_active = _is_active(row)
        if not is_active and not SEARCH_INCLUDE_EXPIRED:
            continue

        text = f"{row['heading']} {row['content']} {row['number']} {row['doc_code']}"
        score = _score(text, query_tokens, normalized_query)
        if score < min_score:
            continue

        snippet = row["content"].strip().replace("\n", " ")
        if len(snippet) > SNIPPET_LENGTH:
            snippet = snippet[: SNIPPET_LENGTH - 3] + "..."
        if not is_active:
            score *= 0.45
        citation = _citation(row, score)
        results.append(SearchResult(section=row, score=score, snippet=snippet, citation=citation))

    results.sort(key=lambda item: item.score, reverse=True)
    return results[:top_k]
