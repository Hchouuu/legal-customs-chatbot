from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import DATA_ROOT, FRONTEND_DIR, RAW_DOCS_DIR, SCORE_THRESHOLD, TOP_K
from .database import (
    add_conversation,
    fetch_history,
    get_db,
    init_db,
    list_documents,
)
from .ingest import ingest_file, ingest_folder, load_metadata_map, reconcile_versions
from .retrieval import SearchResult, search
from .schemas import ChatRequest, ChatResponse, IngestRequest


app = FastAPI(title="Legal Customs Chatbot API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="static")


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/")
def home():
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy giao diện frontend")
    return FileResponse(str(index_path))


def _ensure_session(session_id: Optional[str]) -> str:
    if session_id:
        return session_id
    import uuid

    return str(uuid.uuid4())


def _compose_answer(matches: list[SearchResult]) -> str:
    if not matches:
        return (
            "Không tìm thấy quy định pháp luật liên quan trong dữ liệu hiện có. "
            "Vui lòng kiểm tra lại từ khóa hoặc bổ sung thêm tài liệu."
        )

    top = matches[0]
    ref = top.citation["section_label"]
    doc = top.citation["doc_code"]
    title = top.citation["title"]
    status = top.citation["status"]

    if status == "superseded":
        status_label = "đã được thay thế"
    elif status == "expired":
        status_label = f"hiệu lực đến {top.citation['effective_to']}" if top.citation["effective_to"] else "chưa rõ hiệu lực"
    else:
        status_label = "đang còn hiệu lực"

    lines = [
        "Kết quả phù hợp nhất:",
        f"- {ref} ({doc}): {top.snippet}",
        f"- Văn bản: {title} | Tình trạng: {status_label}",
    ]
    if len(matches) > 1:
        lines.append(f"- Có thêm {len(matches)-1} kết quả liên quan khác trong dữ liệu.")

    lines.append(
        "Lưu ý: Kết quả chỉ dựa trên điều/khoản truy xuất được, không suy diễn ngoài dữ liệu."
    )
    return "\n".join(lines)


@app.get("/api/docs")
def api_docs():
    with get_db() as conn:
        docs = list_documents(conn)
    return {"items": docs}


@app.get("/api/docs/{doc_code}")
def api_docs_detail(doc_code: str):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM legal_documents WHERE doc_code = ?", (doc_code,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy văn bản")
        sections = conn.execute(
            """
            SELECT section_type, number, heading, content, parent_dieu
            FROM legal_sections
            WHERE document_id = ?
            ORDER BY section_type, id
            """,
            (row["id"],),
        ).fetchall()
    return {"document": dict(row), "sections": [dict(s) for s in sections]}


@app.post("/api/chat")
def api_chat(payload: ChatRequest):
    question = payload.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Câu hỏi không được để trống")

    session_id = _ensure_session(payload.session_id)
    with get_db() as conn:
        matches = search(conn, question, top_k=TOP_K, min_score=SCORE_THRESHOLD)
        answer = _compose_answer(matches)
        citations = [m.citation for m in matches[:1]]
        sources = [m.citation["doc_code"] for m in matches]
        add_conversation(conn, session_id, question, answer, citations)

    return ChatResponse(
        session_id=session_id,
        found=bool(matches),
        answer=answer,
        citations=citations,
        sources=sources,
    )


@app.get("/api/history/{session_id}")
def api_history(session_id: str, limit: int = 20):
    with get_db() as conn:
        history = fetch_history(conn, session_id, limit=limit)
    return {"session_id": session_id, "items": history}


@app.post("/api/admin/ingest")
def api_admin_ingest(payload: Optional[IngestRequest] = None):
    payload = payload or IngestRequest()
    folder = payload.folder
    paths = payload.paths

    target = Path(folder) if folder else RAW_DOCS_DIR
    if not target.is_absolute():
        target = DATA_ROOT / target

    metadata_map = load_metadata_map(DATA_ROOT / "metadata.json")
    with get_db() as conn:
        if paths:
            succeeded = 0
            failed = 0
            items = []
            for relative in paths:
                file_path = target / relative if not Path(relative).is_absolute() else Path(relative)
                if not file_path.exists():
                    failed += 1
                    items.append({"file": str(relative), "status": "error", "error": "Khong tim thay file"})
                    continue
                try:
                    summary = ingest_file(conn, file_path, metadata_map=metadata_map)
                    succeeded += 1
                    items.append({"file": file_path.name, "status": "ok", "result": summary})
                except Exception as exc:
                    failed += 1
                    items.append({"file": file_path.name, "status": "error", "error": str(exc)})
            total = len(paths)
            reconcile_versions(conn)
            version_reconciled = True
        else:
            report = ingest_folder(conn, target, metadata_map=metadata_map)
            succeeded = report["success"]
            failed = report["failed"]
            total = report["total"]
            items = report["items"]
            version_reconciled = report.get("version_reconciled", True)

    return {"total": total, "success": succeeded, "failed": failed, "items": items, "version_reconciled": version_reconciled}
