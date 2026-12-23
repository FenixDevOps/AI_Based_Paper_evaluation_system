"""Tests for secure multipart file uploads (valid PDF, invalid, empty, oversized, duplicate, auth)."""

import pymupdf

from backend.tests.conftest import auth_headers, register_and_token


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 80), text, fontsize=12)
    data = doc.tobytes()
    doc.close()
    return data


def test_upload_validations(client):
    t_tok, _ = register_and_token(client, full_name="Teacher", email="ut@college.edu", role="teacher")
    s_tok, _ = register_and_token(client, full_name="Student", email="us@college.edu", role="student")

    exam = client.post(
        "/exams",
        json={"code": "CS301", "title": "Upload Exam", "subject": "DBMS", "exam_date": "2026-12-28", "status": "active"},
        headers=auth_headers(t_tok),
    ).json()
    eid = exam["id"]

    # Unauthorized upload
    pdf_bytes = _make_pdf_bytes("Q1: Explain DBMS.\nAnswer: Software managing data.")
    assert client.post("/upload", data={"exam_id": eid}, files={"file": ("sheet.pdf", pdf_bytes, "application/pdf")}).status_code == 401
    # Teacher cannot upload as student
    assert client.post("/upload", data={"exam_id": eid}, files={"file": ("sheet.pdf", pdf_bytes, "application/pdf")}, headers=auth_headers(t_tok)).status_code == 403

    # Unsupported executable rejected
    bad_ext = client.post(
        "/upload",
        data={"exam_id": eid},
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        headers=auth_headers(s_tok),
    )
    assert bad_ext.status_code == 400

    # Fake magic bytes rejected
    spoof = client.post(
        "/upload",
        data={"exam_id": eid},
        files={"file": ("fake.pdf", b"not really a pdf", "application/pdf")},
        headers=auth_headers(s_tok),
    )
    assert spoof.status_code == 400

    # Empty file rejected
    empty = client.post(
        "/upload",
        data={"exam_id": eid},
        files={"file": ("empty.pdf", b"", "application/pdf")},
        headers=auth_headers(s_tok),
    )
    assert empty.status_code == 400

    # Oversized file (> 1 MB test limit) rejected
    big_pdf = pdf_bytes + (b"0" * (1024 * 1024 + 50))
    too_big = client.post(
        "/upload",
        data={"exam_id": eid},
        files={"file": ("big.pdf", big_pdf, "application/pdf")},
        headers=auth_headers(s_tok),
    )
    assert too_big.status_code == 413

    # Valid PDF upload with path-traversal name sanitized
    ok = client.post(
        "/upload",
        data={"exam_id": eid},
        files={"file": ("../../evil_sheet.pdf", pdf_bytes, "application/pdf")},
        headers=auth_headers(s_tok),
    )
    assert ok.status_code == 201
    body = ok.json()
    assert body["original_filename"] == "evil_sheet.pdf"
    assert body["ocr_status"] == "Uploaded"

    # Duplicate submission for same student + exam rejected (409)
    dup = client.post(
        "/upload",
        data={"exam_id": eid},
        files={"file": ("second.pdf", pdf_bytes, "application/pdf")},
        headers=auth_headers(s_tok),
    )
    assert dup.status_code == 409
