from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=4000)
    session_id: Optional[str] = None


class Citation(BaseModel):
    doc_code: str
    title: str
    section_type: str
    section_number: Optional[str] = None
    section_label: str
    effective_from: Optional[str] = None
    effective_to: Optional[str] = None
    status: str
    score: float


class ChatResponse(BaseModel):
    session_id: str
    found: bool
    answer: str
    citations: List[Citation]
    sources: List[str]


class IngestRequest(BaseModel):
    folder: Optional[str] = None
    paths: List[str] = Field(default_factory=list)


class IngestResponse(BaseModel):
    total: int
    success: int
    failed: int
    items: list[dict]
