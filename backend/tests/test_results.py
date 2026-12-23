"""Tests for result privacy, analytics summary endpoint, and cross-user authorization."""

from backend.tests.conftest import auth_headers, register_and_token


def test_analytics_requires_teacher_and_results_empty_initially(client):
    t_tok, _ = register_and_token(client, full_name="Teacher", email="rt@college.edu", role="teacher")
    s_tok, _ = register_and_token(client, full_name="Student", email="rs@college.edu", role="student")

    assert client.get("/results", headers=auth_headers(t_tok)).json() == []
    assert client.get("/results", headers=auth_headers(s_tok)).json() == []
    assert client.get("/analytics/summary", headers=auth_headers(s_tok)).status_code == 403

    an = client.get("/analytics/summary", headers=auth_headers(t_tok))
    assert an.status_code == 200
    assert an.json()["total_results"] == 0
    assert len(an.json()["marks_distribution"]) == 5


def test_submission_privacy_between_students(client):
    import pymupdf

    t_tok, _ = register_and_token(client, full_name="Teacher", email="pt@college.edu", role="teacher")
    s1_tok, _ = register_and_token(client, full_name="Stu 1", email="ps1@college.edu", role="student")
    s2_tok, _ = register_and_token(client, full_name="Stu 2", email="ps2@college.edu", role="student")

    eid = client.post(
        "/exams",
        json={"code": "CS301", "title": "Privacy Exam", "subject": "DBMS", "exam_date": "2026-12-28", "status": "active"},
        headers=auth_headers(t_tok),
    ).json()["id"]

    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_text((50, 80), "Q1: Test\nAnswer: Test answer.")
    pdf_bytes = doc.tobytes()
    doc.close()

    sub_id = client.post(
        "/upload",
        data={"exam_id": eid},
        files={"file": ("sheet.pdf", pdf_bytes, "application/pdf")},
        headers=auth_headers(s1_tok),
    ).json()["id"]

    # Student 2 CANNOT access Student 1's submission
    assert client.get(f"/submissions/{sub_id}", headers=auth_headers(s2_tok)).status_code == 403
    assert client.get("/submissions", headers=auth_headers(s2_tok)).json() == []
    assert len(client.get("/submissions", headers=auth_headers(s1_tok)).json()) == 1
