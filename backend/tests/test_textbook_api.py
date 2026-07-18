import hashlib
import logging

import fitz
import pytest
from fastapi.testclient import TestClient

from main import DEFAULT_MAX_UPLOAD_BYTES, create_app


def make_pdf(*, with_text: bool = True) -> bytes:
    document = fitz.open()
    page = document.new_page()
    if with_text:
        page.insert_text(
            (72, 72),
            "Sets contain elements. This page explains membership and subset relations.",
        )
    document.set_toc([[1, "Sets and relations", 1]])
    source = document.tobytes(deflate=True)
    document.close()
    return source


def test_upload_list_detail_page_text_and_deduplication_flow(tmp_path):
    client = TestClient(create_app(tmp_path))
    source = make_pdf()
    textbook_id = hashlib.sha256(source).hexdigest()

    upload = client.post(
        "/api/textbooks",
        files={"file": ("sets.pdf", source, "application/pdf")},
        data={"title": "集合入门", "subject": "数学", "grade": "高中一年级"},
    )

    assert upload.status_code == 201
    payload = upload.json()
    textbook = payload["data"]["textbook"]
    assert payload["code"] == 0
    assert textbook["id"] == textbook_id
    assert textbook["sha256"] == textbook_id
    assert textbook["title"] == "集合入门"
    assert textbook["subject"] == "数学"
    assert textbook["grade"] == "高中一年级"
    assert textbook["requires_ocr"] is False
    assert payload["data"]["sections"][0]["title"] == "Sets and relations"

    duplicate = client.post(
        "/api/textbooks",
        files={"file": ("renamed.pdf", source, "application/pdf")},
    )
    listing = client.get("/api/textbooks")
    detail = client.get(f"/api/textbooks/{textbook_id}")
    page = client.get(f"/api/textbooks/{textbook_id}/pages/1")

    assert duplicate.status_code == 200
    assert duplicate.json()["data"]["textbook"]["id"] == textbook_id
    assert listing.json()["data"]["total"] == 1
    assert listing.json()["data"]["items"][0]["id"] == textbook_id
    assert detail.json()["data"] == payload["data"]
    assert page.json()["data"]["textbook_id"] == textbook_id
    assert "membership" in page.json()["data"]["text"].lower()


def test_duplicate_upload_atomically_merges_nonempty_metadata_only(tmp_path):
    client = TestClient(create_app(tmp_path))
    source = make_pdf()
    first = client.post(
        "/api/textbooks",
        files={"file": ("sets.pdf", source, "application/pdf")},
        data={"title": "Original title", "subject": "Mathematics"},
    )
    textbook = first.json()["data"]["textbook"]
    textbook_id = textbook["id"]
    book_dir = tmp_path / "textbooks" / textbook_id
    source_path = book_dir / "source.pdf"
    page_path = book_dir / "pages" / "0001.json"
    source_modified = source_path.stat().st_mtime_ns
    page_modified = page_path.stat().st_mtime_ns

    duplicate = client.post(
        "/api/textbooks",
        files={"file": ("renamed.pdf", source, "application/pdf")},
        data={
            "title": "  Updated title  ",
            "subject": "   ",
            "grade": " Grade 10 ",
        },
    )

    updated = duplicate.json()["data"]["textbook"]
    assert first.status_code == 201
    assert duplicate.status_code == 200
    assert updated["title"] == "Updated title"
    assert updated["subject"] == "Mathematics"
    assert updated["grade"] == "Grade 10"
    assert updated["filename"] == "sets.pdf"
    assert updated["created_at"] == textbook["created_at"]
    assert source_path.stat().st_mtime_ns == source_modified
    assert page_path.stat().st_mtime_ns == page_modified
    assert source_path.read_bytes() == source


def test_scanned_pdf_is_explicitly_marked_as_requiring_ocr(tmp_path):
    client = TestClient(create_app(tmp_path))

    response = client.post(
        "/api/textbooks",
        files={"file": ("scan.pdf", make_pdf(with_text=False), "application/pdf")},
    )

    textbook = response.json()["data"]["textbook"]
    assert response.status_code == 201
    assert textbook["requires_ocr"] is True
    assert textbook["ocr_reason"] == "no_extractable_text"
    assert textbook["text_char_count"] == 0


def test_health_contract_and_default_upload_limit(tmp_path):
    app = create_app(tmp_path)
    client = TestClient(app)

    expected = {
        "code": 0,
        "msg": "success",
        "data": {"service": "ZhiWeave", "status": "ok", "version": "0.1.0"},
    }
    assert client.get("/api/sys_check").json() == expected
    assert client.get("/api/sys_health").json() == expected
    assert app.state.max_upload_bytes == DEFAULT_MAX_UPLOAD_BYTES


def test_local_vite_origin_is_allowed_by_cors(tmp_path):
    client = TestClient(create_app(tmp_path))

    response = client.options(
        "/api/sys_check",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_upload_larger_than_configured_limit_is_rejected(tmp_path):
    client = TestClient(create_app(tmp_path, max_upload_bytes=16))

    response = client.post(
        "/api/textbooks",
        files={"file": ("large.pdf", b"%PDF-" + b"x" * 16, "application/pdf")},
    )

    assert response.status_code == 413
    assert response.json()["code"] == 413
    assert "upload limit" in response.json()["msg"]
    assert not (tmp_path / "textbooks").exists()


def test_uppercase_pdf_with_octet_stream_content_type_is_accepted(tmp_path):
    client = TestClient(create_app(tmp_path))

    response = client.post(
        "/api/textbooks",
        files={
            "file": (
                "SETS.PDF",
                make_pdf(),
                "application/octet-stream",
            )
        },
    )

    assert response.status_code == 201
    assert response.json()["data"]["textbook"]["filename"] == "SETS.PDF"


@pytest.mark.parametrize(
    ("filename", "content_type", "message"),
    [
        ("sets.txt", "application/pdf", "filename must end with .pdf"),
        ("sets.pdf", "text/plain", "unsupported PDF Content-Type"),
    ],
)
def test_upload_rejects_invalid_filename_or_explicit_content_type(
    tmp_path, filename, content_type, message
):
    client = TestClient(create_app(tmp_path))

    response = client.post(
        "/api/textbooks",
        files={"file": (filename, make_pdf(), content_type)},
    )

    assert response.status_code == 422
    assert response.json()["code"] == 422
    assert message in response.json()["msg"]
    assert not (tmp_path / "textbooks").exists()


def test_invalid_pdf_missing_artifact_and_bad_page_use_error_envelope(tmp_path):
    client = TestClient(create_app(tmp_path))

    invalid = client.post(
        "/api/textbooks",
        files={"file": ("fake.pdf", b"not a pdf", "application/pdf")},
    )
    missing = client.get(f"/api/textbooks/{'f' * 64}")
    invalid_page = client.get(f"/api/textbooks/{'f' * 64}/pages/0")

    assert invalid.status_code == 422
    assert invalid.json() == {
        "code": 422,
        "msg": "uploaded file is not a PDF",
        "data": None,
    }
    assert missing.status_code == 404
    assert missing.json()["code"] == 404
    assert invalid_page.status_code == 422
    assert invalid_page.json()["code"] == 422


def test_corrupt_artifact_response_is_sanitized_but_logged(tmp_path, caplog):
    app = create_app(tmp_path)
    client = TestClient(app)
    upload = client.post(
        "/api/textbooks",
        files={"file": ("sets.pdf", make_pdf(), "application/pdf")},
    )
    textbook_id = upload.json()["data"]["textbook"]["id"]
    manifest_path = tmp_path / "textbooks" / textbook_id / "manifest.json"
    manifest_path.write_text("{invalid", encoding="utf-8")

    with caplog.at_level(logging.ERROR, logger="zhiweave.api"):
        response = client.get(f"/api/textbooks/{textbook_id}")

    assert response.status_code == 500
    assert response.json() == {
        "code": 500,
        "msg": "stored textbook data is corrupted",
        "data": None,
    }
    assert str(manifest_path) not in response.text
    assert "Stored artifact is corrupt" in caplog.text


def test_unhandled_storage_error_uses_sanitized_json_envelope(
    tmp_path, monkeypatch, caplog
):
    app = create_app(tmp_path)
    private_path = tmp_path / "private" / "manifest.json"

    def fail_listing():
        raise OSError(f"cannot read {private_path}")

    monkeypatch.setattr(
        app.state.textbook_repository, "list_textbooks", fail_listing
    )
    client = TestClient(app, raise_server_exceptions=False)

    with caplog.at_level(logging.ERROR, logger="zhiweave.api"):
        response = client.get("/api/textbooks")

    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {
        "code": 500,
        "msg": "internal server error",
        "data": None,
    }
    assert str(private_path) not in response.text
    assert "Unhandled backend error" in caplog.text
