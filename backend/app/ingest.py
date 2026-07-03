from __future__ import annotations

import json
from datetime import datetime, timedelta
import re
import unicodedata
from pathlib import Path
from typing import Optional

from .database import clear_sections, insert_sections, set_document, upsert_document
from .parser import extract_doc_code_from_name, extract_doc_title, extract_raw_text, parse_sections


def load_metadata_map(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    mapping: dict[str, dict] = {}
    for item in data:
        key = item.get("code") or item.get("file")
        if key:
            key_text = str(key).strip()
            mapping[key_text] = item
            mapping[_normalize_key(key_text)] = item
    return mapping


def _normalize_code(code: str) -> str:
    return _normalize_key(code)


def _normalize_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value.lower())
    normalized = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return (
        normalized
        .replace(" ", "")
        .replace("-", "")
        .replace("_", "")
        .replace("/", "")
        .replace(".", "")
    )


def _split_codes(value: Optional[str]) -> list[str]:
    if not value:
        return []
    parts = [p.strip() for p in re.split(r"[,;|]", str(value)) if p.strip()]
    return [p for p in parts if p]


def _date_before(date_text: str) -> Optional[str]:
    try:
        parsed = datetime.strptime(date_text.strip(), "%Y-%m-%d").date()
    except Exception:
        return None
    return (parsed - timedelta(days=1)).isoformat()


def _collect_replacement_links(conn) -> dict[str, set[str]]:
    rows = conn.execute("SELECT doc_code, replaces, replaced_by FROM legal_documents").fetchall()

    links: dict[str, set[str]] = {}
    for row in rows:
        replacer_code = row["doc_code"]
        for old_code in _split_codes(row["replaces"]) + _split_codes(row["replaced_by"]):
            links.setdefault(_normalize_code(old_code), set()).add(replacer_code)
    return links


def _reconcile_versions(conn) -> None:
    rows = conn.execute(
        "SELECT doc_code, effective_from, effective_to, replaced_by, status FROM legal_documents"
    ).fetchall()
    by_code = {_normalize_code(r["doc_code"]): r for r in rows}

    replace_links = _collect_replacement_links(conn)
    for old_code_norm, replacers in replace_links.items():
        old_row = by_code.get(old_code_norm)
        if not old_row:
            continue

        old_doc_code = old_row["doc_code"]
        current_replaced_by = set(_split_codes(old_row["replaced_by"]))
        current_replaced_by.update(replacers)

        replace_dates = []
        for rep in replacers:
            rep_row = by_code.get(_normalize_code(rep))
            if rep_row and rep_row["effective_from"]:
                replace_dates.append(rep_row["effective_from"])

        set_to = old_row["effective_to"]
        if not set_to and replace_dates:
            valid_dates = [_date_before(d) for d in replace_dates]
            valid_dates = [d for d in valid_dates if d]
            if valid_dates:
                set_to = sorted(valid_dates)[0]

        set_document(
            conn,
            doc_code=old_doc_code,
            effective_to=set_to,
            status="replaced",
            replaced_by="; ".join(sorted(current_replaced_by)),
        )


def reconcile_versions(conn) -> None:
    _reconcile_versions(conn)


def _meta_lookup(meta_map: dict[str, dict], file_path: Path) -> dict:
    stem = file_path.stem
    stem_key = _normalize_key(stem)
    if stem in meta_map:
        return meta_map[stem]
    if stem_key in meta_map:
        return meta_map[stem_key]
    for key, value in meta_map.items():
        if key.lower() in stem.lower() or stem.lower() in key.lower():
            return value
        if _normalize_key(key) in stem_key or stem_key in _normalize_key(key):
            return value
    return {}


def ingest_file(conn, file_path: Path, metadata_map: Optional[dict[str, dict]] = None) -> dict:
    print(f"[INGEST] Dang xu ly: {file_path.name}")
    metadata = _meta_lookup(metadata_map or {}, file_path) if metadata_map is not None else {}
    doc_code = metadata.get("code") or extract_doc_code_from_name(file_path.stem)
    title = metadata.get("title") or extract_doc_title(file_path.stem)
    if not title:
        title = extract_doc_title(file_path.stem)

    document_id = upsert_document(
        conn,
        doc_code=doc_code,
        title=title,
        effective_from=metadata.get("effective_from"),
        effective_to=metadata.get("effective_to"),
        replaces=metadata.get("replaces"),
        replaced_by=metadata.get("replaced_by"),
        status=metadata.get("status", "active"),
    )
    clear_sections(conn, document_id)
    raw = extract_raw_text(file_path)
    sections = parse_sections(raw)
    insert_sections(conn, document_id, sections, source_file=str(file_path.name))
    print(f"[INGEST] Hoan tat: {file_path.name} | sections={len(sections)}")
    return {
        "doc_code": doc_code,
        "title": title,
        "sections": len(sections),
        "file": str(file_path),
    }


def ingest_folder(conn, folder: Path, metadata_map: Optional[dict[str, dict]] = None) -> dict:
    if not folder.exists():
        raise FileNotFoundError(f"Khong tim thay thu muc {folder}")

    files = [
        p
        for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in {".docx", ".doc", ".txt", ".pdf"}
    ]
    files.sort(key=lambda p: p.name.lower())

    report = {"total": 0, "success": 0, "failed": 0, "items": []}
    for file_path in files:
        report["total"] += 1
        print(f"[INGEST] Dang xu ly file: {file_path.name} ({report['total']}/{len(files)})")
        try:
            summary = ingest_file(conn, file_path, metadata_map=metadata_map)
            report["success"] += 1
            report["items"].append({"file": file_path.name, "status": "ok", "result": summary})
        except Exception as exc:
            report["failed"] += 1
            report["items"].append({"file": file_path.name, "status": "error", "error": str(exc)})

    _reconcile_versions(conn)
    report["version_reconciled"] = True

    return report
