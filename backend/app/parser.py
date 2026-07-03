from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
import time
from pathlib import Path
from typing import Optional

from docx import Document
from pypdf import PdfReader


def _looks_corrupted_text(text: str) -> bool:
    markers = (
        "Ã",
        "Â",
        "â",
        "ï",
        "€",
        "ƒ",
        "„",
        "…",
        "†",
        "“",
        "”",
        "˜",
        "�",
    )
    if "??" in text:
        return True
    if "???" in text:
        return True
    return any(ch in text for ch in markers)


def _repair_encoding(text: str) -> str:
    if not text or not _looks_corrupted_text(text):
        return text

    candidates: list[str] = [text]
    for src in ("cp1252", "latin-1", "cp1258"):
        for dst in ("utf-8", "utf-16", "utf-16le", "utf-16be", "utf-16le"):
            try:
                candidates.append(text.encode(src).decode(dst))
            except Exception:
                continue

    def score(v: str) -> float:
        if not v:
            return float("inf")
        broken = v.count("?") + v.count("�")
        broken += sum(1 for ch in v if ord(ch) in range(0x00, 0x08))
        broken += 10 * sum(1 for ch in ("Ã", "Â", "â", "ï") if ch in v)
        return broken

    best = min(candidates, key=score)
    return best


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _strip_accents_with_map(text: str) -> tuple[str, list[int]]:
    flat_chars: list[str] = []
    index_map: list[int] = []
    for idx, ch in enumerate(text):
        decomp = "".join(c for c in unicodedata.normalize("NFKD", ch) if unicodedata.category(c) != "Mn")
        for out_ch in decomp:
            flat_chars.append(out_ch)
            index_map.append(idx)
    return "".join(flat_chars), index_map


def _map_offset(index_map: list[int], offset: int) -> int:
    if not index_map:
        return 0
    if offset < 0:
        return 0
    if offset >= len(index_map):
        return len(index_map)
    return index_map[offset]


def _normalize_text(raw: str) -> str:
    if not raw:
        return ""
    text = _repair_encoding(raw)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()


def _extract_docx_via_loffice(file_path: Path) -> str:
    soffice = _pick_command("soffice.exe", "soffice")
    if not soffice:
        return ""

    with tempfile.TemporaryDirectory() as temp_dir:
        out_dir = Path(temp_dir)
        _run([
            soffice,
            "--headless",
            "--convert-to",
            "txt:Text",
            "--outdir",
            str(out_dir),
            str(file_path),
        ], timeout=120)
        converted = out_dir / f"{file_path.stem}.txt"
        if not converted.exists():
            txt_candidates = list(out_dir.glob("*.txt"))
            if not txt_candidates:
                return ""
            converted = txt_candidates[0]
        return extract_text_from_txt(converted)


def _pick_command(*candidates: str) -> Optional[str]:
    for candidate in candidates:
        found = shutil.which(candidate)
        if found:
            return found

    for candidate in candidates:
        path = Path(r"C:\Program Files") / "LibreOffice" / "program" / candidate
        if path.exists():
            return str(path)
    return None


def _env_flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name, "").strip().lower()
    if not value:
        return default
    return value not in {"0", "false", "no", "off"}


def extract_doc_code_from_name(stem: str) -> str:
    s = _strip_accents(stem.upper())
    s = s.replace("_", " ").replace("-", " ").replace(".", " ")
    s = re.sub(r"\s+", " ", s).strip()

    m = re.search(r"\b(\d{1,3})\s+(\d{4})\s+QH13\b", s)
    if m:
        return f"{m.group(1)}/2014/QH13"

    m = re.search(r"\b(\d{1,3})\s+(\d{4})\s+ND\s*CP\b", s)
    if m:
        return f"{m.group(1)}/{m.group(2)}/ND-CP"

    m = re.search(r"\b(\d{1,3})\s+(\d{4})\s+TT\s*BTC\b", s)
    if m:
        return f"{m.group(1)}/{m.group(2)}/TT-BTC"

    return s.replace(" ", "/")


def extract_doc_title(stem: str) -> str:
    s = _strip_accents(stem.upper())
    s = s.replace("_", " ").replace("-", " ").strip()

    if "TT BTC" in s or "TTBTC" in s:
        m = re.search(r"(\d+)\s+\d{4}", s)
        if m:
            return f"Thong tu {extract_doc_code_from_name(stem)}"
        return "Thong tu"

    if "ND CP" in s or "N D CP" in s:
        return f"Nghi dinh {extract_doc_code_from_name(stem)}"

    if "LUAT" in s or "LA AT" in s:
        return f"Luat Hai quan {stem}"

    return stem.replace("_", " ")


def _run(cmd: list[str], timeout: int = 60) -> str:
    proc = subprocess.run(
        cmd,
        check=True,
        shell=False,
        capture_output=True,
        text=False,
        timeout=timeout,
    )
    data = proc.stdout or b""
    for encoding in ("utf-8", "utf-16", "utf-16le", "cp1258", "cp1252", "latin-1"):
        try:
            return _repair_encoding(data.decode(encoding))
        except Exception:
            continue
    return _repair_encoding(data.decode("utf-8", errors="replace"))


def extract_text_from_docx(file_path: Path) -> str:
    doc = Document(file_path)
    text = "\n".join((p.text or "") for p in doc.paragraphs).strip()
    normalized = _normalize_text(text)
    if not _looks_corrupted_text(normalized):
        return normalized

    fallback = _extract_docx_via_loffice(file_path)
    if fallback and not _looks_corrupted_text(fallback):
        return _normalize_text(fallback)
    return normalized


def extract_text_from_txt(file_path: Path) -> str:
    encodings = ["utf-8", "utf-16", "utf-16-le", "utf-16-be", "cp1258", "latin-1"]
    last_error: Exception | None = None
    for encoding in encodings:
        try:
            return _normalize_text(file_path.read_text(encoding=encoding, errors="replace"))
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Khong doc duoc file txt {file_path}: {last_error}")


def _extract_pdf_with_ocr(file_path: Path) -> str:
    try:
        from pdf2image import convert_from_path
        import pytesseract
    except Exception as exc:
        raise RuntimeError("PDF scan but OCR package chua duoc cai (pdf2image/pytesseract).") from exc

    dpi = int(os.getenv("LEGAL_CHAT_PDF_DPI", "300"))
    languages = os.getenv("LEGAL_CHAT_OCR_LANG", "eng+vie")
    thread_count = int(os.getenv("LEGAL_CHAT_PDF_THREADS", "1"))
    max_pages = int(os.getenv("LEGAL_CHAT_OCR_MAX_PAGES", "0") or "0")
    start_page = int(os.getenv("LEGAL_CHAT_OCR_START_PAGE", "1") or "1")
    if start_page <= 0:
        start_page = 1

    print(
        f"[OCR] Start {file_path.name} | dpi={dpi} | start_page={start_page} | thread={thread_count} | "
        f"max_pages={max_pages if max_pages > 0 else 'all'} | lang={languages}",
        flush=True,
    )

    all_pages = convert_from_path(
        str(file_path),
        dpi=dpi,
        fmt="png",
        first_page=start_page,
        thread_count=thread_count,
    )
    if max_pages > 0:
        all_pages = all_pages[:max_pages]

    total_pages = len(all_pages)
    print(f"[OCR] Tong trang se xu ly: {total_pages}", flush=True)

    results = []
    for idx, page in enumerate(all_pages, start=1):
        t0 = time.time()
        text = _repair_encoding(pytesseract.image_to_string(page, lang=languages))
        dur = time.time() - t0
        print(f"[OCR] Trang {idx}/{total_pages} xong: {len(text or '')} ky tu ({dur:.2f}s)", flush=True)
        if text:
            results.append(text.strip())
    return "\n".join(t for t in results if t)


def extract_text_from_pdf(file_path: Path) -> str:
    texts = []
    reader = PdfReader(str(file_path))
    for page in reader.pages:
        try:
            extracted = _repair_encoding(page.extract_text() or "")
        except Exception:
            extracted = ""
        if extracted and extracted.strip():
            texts.append(extracted.strip())

    text = "\n".join(texts).strip()
    if text:
        return text

    if not _env_flag("LEGAL_CHAT_PDF_OCR_ENABLED", True):
        print(f"[PDF] Khong co van ban cua {file_path.name} va OCR da duoc tat.", flush=True)
        return ""

    return _extract_pdf_with_ocr(file_path)


def extract_text_from_doc_legacy(file_path: Path) -> str:
    antiword = _pick_command("antiword.exe", "antiword")
    if antiword:
        try:
            return _run([antiword, str(file_path)]).strip()
        except Exception:
            pass

    catdoc = _pick_command("catdoc.exe", "catdoc")
    if catdoc:
        try:
            return _run([catdoc, str(file_path)]).strip()
        except Exception:
            pass

    soffice = _pick_command("soffice.exe", "soffice")
    if not soffice:
        raise RuntimeError(
            "Khong co antiword/catdoc/soffice de xu ly file .doc. Hay cai cong cu hoac chuyen .doc sang .docx."
        )

    with tempfile.TemporaryDirectory() as temp_dir:
        out_dir = Path(temp_dir)
        _run([soffice, "--headless", "--convert-to", "txt:Text", "--outdir", str(out_dir), str(file_path)], timeout=120)
        converted = out_dir / f"{file_path.stem}.txt"
        if not converted.exists():
            txt_candidates = list(out_dir.glob("*.txt"))
            if not txt_candidates:
                raise RuntimeError("LibreOffice convert to text that bai, khong tim thay file txt.")
            converted = txt_candidates[0]
        return extract_text_from_txt(converted)


def extract_raw_text(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix == ".docx":
        return _normalize_text(extract_text_from_docx(file_path))
    if suffix == ".txt":
        return _normalize_text(extract_text_from_txt(file_path))
    if suffix == ".pdf":
        return _normalize_text(extract_text_from_pdf(file_path))
    if suffix == ".doc":
        return _normalize_text(extract_text_from_doc_legacy(file_path))
    return ""


def _match_heading(line: str, marker: str) -> Optional[tuple[str, str]]:
    ascii_line = _strip_accents(line).lower()
    pattern = re.compile(rf"^\s*{marker}\s+([0-9]+(?:\.[0-9]+)?|[ivxlcdm]+)\s*(.*)$")
    m = pattern.match(ascii_line)
    if not m:
        return None
    return m.group(1), line.strip()


def _parse_khoan_chunk(chunk: str, parent_dieu: str | None) -> Optional[dict]:
    lines = [line.strip() for line in re.split(r"\n+", chunk) if line.strip()]
    if not lines:
        return None

    match = _match_heading(lines[0], "khoan")
    if not match:
        return None

    number, _ = match
    content = "\n".join(lines[1:]).strip()
    if not content:
        return None

    return {
        "section_type": "khoan",
        "number": number,
        "parent_dieu": parent_dieu,
        "heading": lines[0],
        "content": content,
    }


def _parse_dieu_chunk(chunk: str) -> list[dict]:
    lines = [line.strip() for line in re.split(r"\n+", chunk) if line.strip()]
    if not lines:
        return []

    match = _match_heading(lines[0], "dieu")
    if not match:
        return []

    dieu_number, _ = match
    body = "\n".join(lines[1:]).strip()
    if not body:
        return []

    # Neu trong dieu co nhieu khoan => tach tieng bang khoan
    khoan_segments = _split_by_marker(body, "khoan", strict=False)
    if len(khoan_segments) >= 2:
        sections = []
        for sub_chunk, _m, _num in khoan_segments:
            sec = _parse_khoan_chunk(sub_chunk, dieu_number)
            if sec:
                sections.append(sec)
        if sections:
            return sections

    return [
        {
            "section_type": "dieu",
            "number": dieu_number,
            "parent_dieu": None,
            "heading": lines[0],
            "content": body,
        }
    ]


def _line_sections(text: str) -> list[dict]:
    lines = [line.strip() for line in re.split(r"\n+", text) if line.strip()]
    if not lines:
        return []

    current_section_type: str | None = None
    current_section_number: str | None = None
    current_parent: str | None = None
    current_title = ""
    current_lines: list[str] = []
    current_dieu: str | None = None
    results: list[dict] = []

    def flush() -> None:
        nonlocal current_section_type, current_section_number, current_parent, current_title, current_lines
        if not current_section_type or not current_lines:
            return
        content = "\n".join(current_lines).strip()
        if content:
            results.append(
                {
                    "section_type": current_section_type,
                    "number": current_section_number,
                    "parent_dieu": current_parent,
                    "heading": current_title,
                    "content": content,
                }
            )
        current_section_type = None
        current_section_number = None
        current_parent = None
        current_title = ""
        current_lines = []

    for line in lines:
        m_dieu = _match_heading(line, "dieu")
        if m_dieu:
            flush()
            current_section_type = "dieu"
            current_section_number = m_dieu[0]
            current_title = line.strip()
            current_parent = None
            current_dieu = current_section_number
            continue

        m_khoan = _match_heading(line, "khoan")
        if m_khoan and current_section_type in {"dieu", "khoan"} and current_dieu:
            flush()
            current_section_type = "khoan"
            current_section_number = m_khoan[0]
            current_title = line.strip()
            current_parent = current_dieu
            continue

        if current_section_type is None:
            current_section_type = "van_ban"
            current_section_number = None
            current_title = "Van ban"
            current_parent = None
        current_lines.append(line)

    flush()

    if sum(1 for s in results if s["section_type"] in {"dieu", "khoan"}) >= 2:
        return results
    return []


def _find_markers(text: str, marker: str, strict: bool = True) -> list[tuple[int, str, str]]:
    normalized, index_map = _strip_accents_with_map(text.lower())
    if strict:
        pattern = re.compile(
            rf"(?im)(^|[\n\r\t.;:,\(\)\[\]\-–—])\s*({marker})\s+([0-9]+(?:\.[0-9]+)?|[ivxlcdm]+)\b"
        )
    else:
        pattern = re.compile(rf"(?i)\b({marker})\s+([0-9]+(?:\.[0-9]+)?|[ivxlcdm]+)\b")

    candidates: list[tuple[int, str, str]] = []
    marker_group = 2 if strict else 1
    num_group = 3 if strict else 2

    for m in pattern.finditer(normalized):
        start = _map_offset(index_map, m.start(marker_group))
        num = m.group(num_group)
        marker_text = m.group(marker_group)
        candidates.append((start, marker_text, num))

    if not candidates:
        return []

    candidates.sort(key=lambda item: item[0])
    filtered = [candidates[0]]
    for item in candidates[1:]:
        if item[0] - filtered[-1][0] < 8:
            continue
        filtered.append(item)
    return filtered


def _split_by_marker(text: str, marker: str, strict: bool = True) -> list[tuple[str, str, str]]:
    markers = _find_markers(text, marker, strict=strict)
    if len(markers) < 2:
        return []

    chunks = []
    for idx, (start, marker_text, num) in enumerate(markers):
        end = len(text) if idx + 1 == len(markers) else markers[idx + 1][0]
        chunk = text[start:end].strip()
        if chunk:
            chunks.append((chunk, marker_text, num))
    return chunks


def parse_sections(raw: str) -> list[dict]:
    text = _normalize_text(raw or "")
    if not text:
        return []

    sections = _line_sections(text)
    if sum(1 for s in sections if s["section_type"] in {"dieu", "khoan"}) >= 2:
        return sections

    chunks = _split_by_marker(text, "dieu", strict=True)
    if len(chunks) >= 2:
        out = []
        for chunk, _m, _num in chunks:
            out.extend(_parse_dieu_chunk(chunk))
        if out:
            return out

    chunks = _split_by_marker(text, "dieu", strict=False)
    if len(chunks) >= 2:
        out = []
        for chunk, _m, _num in chunks:
            out.extend(_parse_dieu_chunk(chunk))
        if out:
            return out

    chunks = _split_by_marker(text, "khoan", strict=False)
    if len(chunks) >= 2:
        out = []
        for chunk, _m, _num in chunks:
            sec = _parse_khoan_chunk(chunk, None)
            if sec:
                out.append(sec)
        if out:
            return out

    return [
        {
            "section_type": "van_ban",
            "number": None,
            "parent_dieu": None,
            "heading": "Van ban",
            "content": text,
        }
    ]
