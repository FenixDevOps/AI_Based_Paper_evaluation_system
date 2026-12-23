"""Tests for question CRUD, rubric sum validation, duplicate protection, and total sync."""

from backend.tests.conftest import auth_headers, register_and_token


def test_question_crud_and_total_marks_sync(client):
    t_tok, _ = register_and_token(client, full_name="Teacher", email="qt@college.edu", role="teacher")
    t2_tok, _ = register_and_token(client, full_name="Teacher2", email="qt2@college.edu", role="teacher")

    exam = client.post(
        "/exams",
        json={"code": "CS301", "title": "DBMS Exam", "subject": "DBMS", "exam_date": "2026-12-28", "status": "active"},
        headers=auth_headers(t_tok),
    ).json()
    eid = exam["id"]

    q1_resp = client.post(
        "/questions",
        json={
            "exam_id": eid,
            "question_number": "Q1",
            "description": "Explain DBMS.",
            "max_marks": 10,
            "reference_answer": "DBMS is software used to store, retrieve, secure, and manage data.",
            "evaluation_rubric": {"Definition": 3, "Explanation": 5, "Example": 2},
            "keywords": ["storage", "retrieval", "security"],
        },
        headers=auth_headers(t_tok),
    )
    assert q1_resp.status_code == 201
    qid = q1_resp.json()["id"]

    # Exam totals updated automatically
    assert client.get(f"/exams/{eid}", headers=auth_headers(t_tok)).json()["total_marks"] == 10.0

    # Duplicate question number rejected
    dup = client.post(
        "/questions",
        json={
            "exam_id": eid,
            "question_number": "q1",
            "description": "Duplicate.",
            "max_marks": 5,
            "reference_answer": "Ref.",
            "evaluation_rubric": {"All": 5},
        },
        headers=auth_headers(t_tok),
    )
    assert dup.status_code == 409

    # Rubric sum mismatch rejected
    bad_rubric = client.post(
        "/questions",
        json={
            "exam_id": eid,
            "question_number": "Q2",
            "description": "Bad rubric.",
            "max_marks": 10,
            "reference_answer": "Ref.",
            "evaluation_rubric": {"Definition": 2, "Explanation": 3},
        },
        headers=auth_headers(t_tok),
    )
    assert bad_rubric.status_code == 400

    # Foreign teacher rejected
    assert client.put(f"/questions/{qid}", json={"description": "Nope"}, headers=auth_headers(t2_tok)).status_code == 403

    # List & update & delete
    assert len(client.get(f"/questions/{eid}", headers=auth_headers(t_tok)).json()) == 1
    upd = client.put(
        f"/questions/{qid}",
        json={"max_marks": 8, "evaluation_rubric": {"Definition": 3, "Explanation": 5}},
        headers=auth_headers(t_tok),
    )
    assert upd.status_code == 200
    assert client.get(f"/exams/{eid}", headers=auth_headers(t_tok)).json()["total_marks"] == 8.0

    assert client.delete(f"/questions/{qid}", headers=auth_headers(t_tok)).status_code == 204
    assert client.get(f"/exams/{eid}", headers=auth_headers(t_tok)).json()["total_marks"] == 0.0
