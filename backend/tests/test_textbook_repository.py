from datetime import datetime, timezone

import fitz
import pytest

from zhiweave.models import (
    EvidenceSpan,
    GraphVersion,
    KnowledgeNode,
    KnowledgeNodeKind,
)
from zhiweave.pdf_extractor import extract_textbook
from zhiweave.repository import (
    TextbookArtifactRepository,
    TextbookNotFoundError,
)


def make_pdf() -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Chapter 1 Sets and elements. Membership connects an element to a set.",
    )
    document.set_toc([[1, "Chapter 1 Sets", 1]])
    source = document.tobytes(deflate=True)
    document.close()
    return source


def test_repository_round_trip_uses_atomic_artifacts(tmp_path):
    source = make_pdf()
    extracted = extract_textbook(source, "sets.pdf", subject="Mathematics")
    repository = TextbookArtifactRepository(tmp_path)

    repository.save_textbook(extracted.detail, extracted.pages, source)

    textbook_id = extracted.detail.textbook.id
    assert repository.get_detail(textbook_id) == extracted.detail
    assert repository.get_page(textbook_id, 1).text.startswith("Chapter 1")
    assert repository.source_path(textbook_id).read_bytes() == source
    assert repository.list_textbooks() == [extracted.detail.textbook]
    assert not list(tmp_path.rglob("*.tmp"))


def test_repository_saves_validated_graph_versions(tmp_path):
    source = make_pdf()
    extracted = extract_textbook(source, "sets.pdf")
    repository = TextbookArtifactRepository(tmp_path)
    repository.save_textbook(extracted.detail, extracted.pages, source)
    textbook_id = extracted.detail.textbook.id
    page_text = repository.get_page(textbook_id, 1).text
    quote = "Membership connects an element to a set."
    quote_start = page_text.index(quote)
    evidence = EvidenceSpan(
        id="evidence_1",
        textbook_id=textbook_id,
        page_number=1,
        quote=quote,
        start_char=quote_start,
        end_char=quote_start + len(quote),
    )
    node = KnowledgeNode(
        id="node_1",
        textbook_id=textbook_id,
        section_id=extracted.detail.sections[0].id,
        kind=KnowledgeNodeKind.CONCEPT,
        title="Membership",
        content="A relation between an element and a set.",
        evidence_ids=[evidence.id],
    )
    graph = GraphVersion(
        id="graph_1",
        textbook_id=textbook_id,
        version=1,
        sections=extracted.detail.sections,
        nodes=[node],
        evidences=[evidence],
        created_at=datetime.now(timezone.utc),
    )

    graph_path = repository.save_graph(graph)

    assert graph_path.is_file()
    assert repository.get_latest_graph(textbook_id) == graph
    assert not list(tmp_path.rglob("*.tmp"))


def test_repository_rejects_graph_evidence_outside_textbook(tmp_path):
    source = make_pdf()
    extracted = extract_textbook(source, "sets.pdf")
    repository = TextbookArtifactRepository(tmp_path)
    repository.save_textbook(extracted.detail, extracted.pages, source)
    textbook_id = extracted.detail.textbook.id
    graph = GraphVersion(
        id="graph_1",
        textbook_id=textbook_id,
        version=1,
        sections=extracted.detail.sections,
        evidences=[
            EvidenceSpan(
                id="evidence_1",
                textbook_id=textbook_id,
                page_number=2,
                quote="Outside the book.",
            )
        ],
        created_at=datetime.now(timezone.utc),
    )

    with pytest.raises(ValueError, match="evidence page exceeds"):
        repository.save_graph(graph)


def test_repository_rejects_evidence_quote_missing_from_page(tmp_path):
    source = make_pdf()
    extracted = extract_textbook(source, "sets.pdf")
    repository = TextbookArtifactRepository(tmp_path)
    repository.save_textbook(extracted.detail, extracted.pages, source)
    textbook_id = extracted.detail.textbook.id
    graph = GraphVersion(
        id="graph_1",
        textbook_id=textbook_id,
        version=1,
        sections=extracted.detail.sections,
        evidences=[
            EvidenceSpan(
                id="evidence_1",
                textbook_id=textbook_id,
                page_number=1,
                quote="This sentence does not occur on the page.",
            )
        ],
        created_at=datetime.now(timezone.utc),
    )

    with pytest.raises(ValueError, match="quote was not found on its page"):
        repository.save_graph(graph)


def test_repository_rejects_evidence_offsets_that_do_not_match_quote(tmp_path):
    source = make_pdf()
    extracted = extract_textbook(source, "sets.pdf")
    repository = TextbookArtifactRepository(tmp_path)
    repository.save_textbook(extracted.detail, extracted.pages, source)
    textbook_id = extracted.detail.textbook.id
    quote = "Membership connects an element to a set."
    graph = GraphVersion(
        id="graph_1",
        textbook_id=textbook_id,
        version=1,
        sections=extracted.detail.sections,
        evidences=[
            EvidenceSpan(
                id="evidence_1",
                textbook_id=textbook_id,
                page_number=1,
                quote=quote,
                start_char=0,
                end_char=len(quote),
            )
        ],
        created_at=datetime.now(timezone.utc),
    )

    with pytest.raises(ValueError, match="offsets do not match its quote"):
        repository.save_graph(graph)


def test_repository_rejects_source_that_does_not_match_stable_id(tmp_path):
    source = make_pdf()
    extracted = extract_textbook(source, "sets.pdf")
    repository = TextbookArtifactRepository(tmp_path)

    with pytest.raises(ValueError, match="SHA256"):
        repository.save_textbook(
            extracted.detail, extracted.pages, source + b"different"
        )


def test_repository_rejects_untrusted_textbook_ids(tmp_path):
    repository = TextbookArtifactRepository(tmp_path)

    with pytest.raises(TextbookNotFoundError, match="invalid textbook id"):
        repository.get_detail("../outside")
