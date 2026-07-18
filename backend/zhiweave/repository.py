from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from pydantic import ValidationError

from .models import GraphVersion, PageText, Textbook, TextbookDetail


TEXTBOOK_ID_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class TextbookArtifactError(RuntimeError):
    pass


class TextbookNotFoundError(TextbookArtifactError):
    pass


class PageNotFoundError(TextbookArtifactError):
    pass


class ArtifactCorruptError(TextbookArtifactError):
    pass


class TextbookArtifactRepository:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.textbooks_dir = self.root / "textbooks"

    def exists(self, textbook_id: str) -> bool:
        return self._manifest_path(textbook_id).is_file()

    def save_textbook(
        self,
        detail: TextbookDetail,
        pages: list[PageText],
        source_pdf: bytes,
    ) -> TextbookDetail:
        textbook = detail.textbook
        if hashlib.sha256(source_pdf).hexdigest() != textbook.id:
            raise ValueError("source PDF SHA256 must equal the textbook id")
        if len(pages) != textbook.page_count:
            raise ValueError("page artifact count must equal textbook page_count")
        if [page.page_number for page in pages] != list(
            range(1, textbook.page_count + 1)
        ):
            raise ValueError("page artifacts must be ordered and contiguous from page 1")
        if any(page.textbook_id != textbook.id for page in pages):
            raise ValueError("all page artifacts must belong to the textbook")
        if any(section.textbook_id != textbook.id for section in detail.sections):
            raise ValueError("all sections must belong to the textbook")
        if any(section.end_page > textbook.page_count for section in detail.sections):
            raise ValueError("section page ranges cannot exceed textbook page_count")

        book_dir = self._book_dir(textbook.id)
        pages_dir = book_dir / "pages"
        pages_dir.mkdir(parents=True, exist_ok=True)
        self._atomic_write_bytes(book_dir / "source.pdf", source_pdf)
        for page in pages:
            self._atomic_write_json(
                pages_dir / f"{page.page_number:04d}.json",
                page.model_dump(mode="json"),
            )
        self._atomic_write_json(
            book_dir / "manifest.json", detail.model_dump(mode="json")
        )
        return detail

    def list_textbooks(self) -> list[Textbook]:
        textbooks = [
            self._read_detail(path).textbook
            for path in self.textbooks_dir.glob("*/manifest.json")
        ]
        return sorted(textbooks, key=lambda item: (item.created_at, item.id), reverse=True)

    def update_textbook_metadata(
        self,
        textbook_id: str,
        *,
        title: str | None = None,
        subject: str | None = None,
        grade: str | None = None,
    ) -> TextbookDetail:
        detail = self.get_detail(textbook_id)
        updates = {
            field: cleaned
            for field, value in {
                "title": title,
                "subject": subject,
                "grade": grade,
            }.items()
            if value is not None and (cleaned := " ".join(value.split()))
        }
        if not updates:
            return detail
        textbook_payload = detail.textbook.model_dump()
        textbook_payload.update(updates)
        updated = TextbookDetail(
            textbook=Textbook.model_validate(textbook_payload),
            sections=detail.sections,
        )
        self._atomic_write_json(
            self._manifest_path(textbook_id), updated.model_dump(mode="json")
        )
        return updated

    def get_detail(self, textbook_id: str) -> TextbookDetail:
        manifest_path = self._manifest_path(textbook_id)
        if not manifest_path.is_file():
            raise TextbookNotFoundError(f"textbook {textbook_id!r} was not found")
        return self._read_detail(manifest_path)

    def get_page(self, textbook_id: str, page_number: int) -> PageText:
        if not self.exists(textbook_id):
            raise TextbookNotFoundError(f"textbook {textbook_id!r} was not found")
        page_path = self._book_dir(textbook_id) / "pages" / f"{page_number:04d}.json"
        if page_number < 1 or not page_path.is_file():
            raise PageNotFoundError(
                f"page {page_number} was not found in textbook {textbook_id!r}"
            )
        try:
            return PageText.model_validate(self._read_json(page_path))
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            raise ArtifactCorruptError(f"invalid page artifact: {page_path}") from exc

    def source_path(self, textbook_id: str) -> Path:
        source_path = self._book_dir(textbook_id) / "source.pdf"
        if not self.exists(textbook_id) or not source_path.is_file():
            raise TextbookNotFoundError(f"textbook {textbook_id!r} was not found")
        return source_path

    def save_graph(self, graph: GraphVersion) -> Path:
        detail = self.get_detail(graph.textbook_id)
        page_count = detail.textbook.page_count
        if any(section.end_page > page_count for section in graph.sections):
            raise ValueError("graph section page ranges exceed textbook page_count")
        if any(evidence.page_number > page_count for evidence in graph.evidences):
            raise ValueError("graph evidence page exceeds textbook page_count")
        for evidence in graph.evidences:
            page_text = self.get_page(graph.textbook_id, evidence.page_number).text
            if evidence.start_char is not None and evidence.end_char is not None:
                if page_text[evidence.start_char : evidence.end_char] != evidence.quote:
                    raise ValueError(
                        f"evidence {evidence.id!r} offsets do not match its quote"
                    )
            elif evidence.quote not in page_text:
                raise ValueError(
                    f"evidence {evidence.id!r} quote was not found on its page"
                )
        graph_dir = self._book_dir(graph.textbook_id) / "graphs"
        graph_dir.mkdir(parents=True, exist_ok=True)
        graph_path = graph_dir / f"v{graph.version:04d}-{graph.id}.json"
        self._atomic_write_json(graph_path, graph.model_dump(mode="json"))
        self._atomic_write_json(
            graph_dir / "latest.json", graph.model_dump(mode="json")
        )
        return graph_path

    def get_latest_graph(self, textbook_id: str) -> GraphVersion | None:
        if not self.exists(textbook_id):
            raise TextbookNotFoundError(f"textbook {textbook_id!r} was not found")
        graph_path = self._book_dir(textbook_id) / "graphs" / "latest.json"
        if not graph_path.is_file():
            return None
        try:
            return GraphVersion.model_validate(self._read_json(graph_path))
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            raise ArtifactCorruptError(f"invalid graph artifact: {graph_path}") from exc

    def _book_dir(self, textbook_id: str) -> Path:
        self._validate_textbook_id(textbook_id)
        return self.textbooks_dir / textbook_id

    def _manifest_path(self, textbook_id: str) -> Path:
        return self._book_dir(textbook_id) / "manifest.json"

    @staticmethod
    def _validate_textbook_id(textbook_id: str) -> None:
        if not TEXTBOOK_ID_PATTERN.fullmatch(textbook_id):
            raise TextbookNotFoundError(f"invalid textbook id {textbook_id!r}")

    def _read_detail(self, path: Path) -> TextbookDetail:
        try:
            return TextbookDetail.model_validate(self._read_json(path))
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            raise ArtifactCorruptError(f"invalid textbook manifest: {path}") from exc

    @staticmethod
    def _read_json(path: Path) -> object:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    @classmethod
    def _atomic_write_json(cls, path: Path, payload: object) -> None:
        data = (
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ).encode("utf-8")
        cls._atomic_write_bytes(path, data)

    @staticmethod
    def _atomic_write_bytes(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, path)
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise
