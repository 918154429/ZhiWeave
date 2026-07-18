from __future__ import annotations

from dataclasses import dataclass

from .models import PageText, TextbookDetail, TextbookListResponse
from .pdf_extractor import extract_textbook, sha256_digest
from .repository import TextbookArtifactRepository


@dataclass(frozen=True)
class TextbookIngestResult:
    detail: TextbookDetail
    created: bool


class TextbookService:
    def __init__(self, repository: TextbookArtifactRepository):
        self.repository = repository

    def ingest_pdf(
        self,
        source_pdf: bytes,
        filename: str,
        *,
        title: str | None = None,
        subject: str | None = None,
        grade: str | None = None,
    ) -> TextbookIngestResult:
        textbook_id = sha256_digest(source_pdf)
        if self.repository.exists(textbook_id):
            detail = self.repository.update_textbook_metadata(
                textbook_id,
                title=title,
                subject=subject,
                grade=grade,
            )
            return TextbookIngestResult(detail=detail, created=False)
        extracted = extract_textbook(
            source_pdf,
            filename,
            title=title,
            subject=subject,
            grade=grade,
        )
        detail = self.repository.save_textbook(
            extracted.detail, extracted.pages, source_pdf
        )
        return TextbookIngestResult(detail=detail, created=True)

    def list_textbooks(self) -> TextbookListResponse:
        items = self.repository.list_textbooks()
        return TextbookListResponse(items=items, total=len(items))

    def get_textbook(self, textbook_id: str) -> TextbookDetail:
        return self.repository.get_detail(textbook_id)

    def get_page(self, textbook_id: str, page_number: int) -> PageText:
        return self.repository.get_page(textbook_id, page_number)
