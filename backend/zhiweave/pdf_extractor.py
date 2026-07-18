from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import fitz

from .models import PageText, Section, Textbook, TextbookDetail


class PdfExtractionError(ValueError):
    pass


@dataclass(frozen=True)
class ExtractedTextbook:
    detail: TextbookDetail
    pages: list[PageText]


def sha256_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extract_textbook(
    source_pdf: bytes,
    filename: str,
    *,
    title: str | None = None,
    subject: str | None = None,
    grade: str | None = None,
) -> ExtractedTextbook:
    if not source_pdf or b"%PDF-" not in source_pdf[:1024]:
        raise PdfExtractionError("uploaded file is not a PDF")

    textbook_id = sha256_digest(source_pdf)
    safe_filename = _safe_filename(filename)
    try:
        document = fitz.open(stream=source_pdf, filetype="pdf")
    except (fitz.FileDataError, RuntimeError, ValueError) as exc:
        raise PdfExtractionError("PDF is invalid or damaged") from exc

    try:
        if document.needs_pass:
            raise PdfExtractionError("password-protected PDFs are not supported")
        if document.page_count < 1:
            raise PdfExtractionError("PDF contains no pages")

        page_texts = [
            document.load_page(index).get_text("text", sort=True).rstrip()
            for index in range(document.page_count)
        ]
        sections = _extract_sections(
            document.get_toc(simple=True), textbook_id, document.page_count
        )
        metadata_title = _clean_text((document.metadata or {}).get("title"))
    except PdfExtractionError:
        raise
    except (RuntimeError, ValueError) as exc:
        raise PdfExtractionError("PDF text or table of contents could not be read") from exc
    finally:
        document.close()

    text_char_count = sum(len(re.sub(r"\s+", "", text)) for text in page_texts)
    text_page_count = sum(bool(re.search(r"\S", text)) for text in page_texts)
    requires_ocr, ocr_reason = _detect_ocr_need(
        page_count=len(page_texts), text_char_count=text_char_count
    )
    resolved_title = (
        _clean_text(title) or metadata_title or _clean_text(Path(safe_filename).stem)
    )
    textbook = Textbook(
        id=textbook_id,
        sha256=textbook_id,
        filename=safe_filename,
        title=resolved_title or "Untitled textbook",
        subject=_clean_text(subject),
        grade=_clean_text(grade),
        page_count=len(page_texts),
        text_page_count=text_page_count,
        text_char_count=text_char_count,
        requires_ocr=requires_ocr,
        ocr_reason=ocr_reason,
        created_at=datetime.now(timezone.utc),
    )
    pages = [
        PageText(
            textbook_id=textbook_id,
            page_number=index,
            text=text,
            char_count=len(text),
        )
        for index, text in enumerate(page_texts, start=1)
    ]
    return ExtractedTextbook(
        detail=TextbookDetail(textbook=textbook, sections=sections), pages=pages
    )


def _extract_sections(
    toc: list[list[object]], textbook_id: str, page_count: int
) -> list[Section]:
    entries: list[tuple[int, str, int, int]] = []
    for index, entry in enumerate(toc):
        if len(entry) < 3:
            continue
        try:
            level = max(1, int(entry[0]))
            title = _clean_text(str(entry[1]))
            page = min(page_count, max(1, int(entry[2])))
        except (TypeError, ValueError):
            continue
        if title:
            entries.append((level, title, page, index))

    sections: list[Section] = []
    for entry_index, (level, title, start_page, source_index) in enumerate(entries):
        end_page = page_count
        for next_level, _, next_page, _ in entries[entry_index + 1 :]:
            if next_level <= level:
                end_page = max(start_page, next_page - 1)
                break
        section_digest = hashlib.sha256(
            f"{textbook_id}\0{source_index}\0{level}\0{title}\0{start_page}".encode(
                "utf-8"
            )
        ).hexdigest()[:20]
        sections.append(
            Section(
                id=f"section_{section_digest}",
                textbook_id=textbook_id,
                title=title,
                level=level,
                start_page=start_page,
                end_page=end_page,
            )
        )
    return sections


def _detect_ocr_need(
    *, page_count: int, text_char_count: int
) -> tuple[bool, str | None]:
    if text_char_count == 0:
        return True, "no_extractable_text"
    if text_char_count < page_count * 8:
        return True, "very_little_extractable_text"
    return False, None


def _safe_filename(filename: str) -> str:
    candidate = (filename or "textbook.pdf").replace("\\", "/").rsplit("/", 1)[-1]
    return candidate.strip() or "textbook.pdf"


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned or None
