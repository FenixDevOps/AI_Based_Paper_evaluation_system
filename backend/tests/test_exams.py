"""Tests for examination CRUD and teacher/student authorization."""

from backend.tests.conftest import auth_headers, register_and_token


def _exam_payload(**overrides):
    data = {
        "code": "CS301",
        "title": "DBMS Mid Term",
        "subject": "DBMS",
        "semester": "Semester V",
        "description": "Core DBMS exam",
        "exam_date": "2026-12-28",
        "duration_minutes": 90,
        "status": "active",
    }
    data.update(overrides)
    return data


def test_exam_crud_and_student_visibility(client):
    t_tok, _ = register_and_token(client, full_name="Teacher One", email="t1@college.edu", role="teacher")
    s_tok, _ = register_and_token(client, full_name="Student One", email="s1@college.edu", role="student")

    created = client.post("/exams", json=_exam_payload(), headers=auth_headers(t_tok))
    assert created.status_code == 201
    exam_id = created.json()["id"]

    # Teacher & student can both retrieve
    assert client.get("/exams", headers=auth_headers(t_tok)).json()["total"] == 1
    assert client.get("/exams", headers=auth_headers(s_tok)).json()["total"] == 1
    assert client.get(f"/exams/{exam_id}", headers=auth_headers(s_tok)).status_code == 200

    # Student cannot create/update/delete
    assert client.post("/exams", json=_exam_payload(), headers=auth_headers(s_tok)).status_code == 403
    assert client.put(f"/exams/{exam_id}", json={"title": "Hacked"}, headers=auth_headers(s_tok)).status_code == 403
    assert client.delete(f"/exams/{exam_id}", headers=auth_headers(s_tok)).status_code == 403

    # Teacher updates exam
    upd = client.put(f"/exams/{exam_id}", json={"title": "DBMS Final"}, headers=auth_headers(t_tok))
    assert upd.status_code == 200
    assert upd.json()["title"] == "DBMS Final"

    # Other teacher cannot edit/delete
    t2_tok, _ = register_and_token(client, full_name="Teacher Two", email="t2@college.edu", role="teacher")
    assert client.put(f"/exams/{exam_id}", json={"title": "Nope"}, headers=auth_headers(t2_tok)).status_code == 403
    assert client.delete(f"/exams/{exam_id}", headers=auth_headers(t2_tok)).status_code == 403

    # Owning teacher deletes exam
    assert client.delete(f"/exams/{exam_id}", headers=auth_headers(t_tok)).status_code == 204
    assert client.get(f"/exams/{exam_id}", headers=auth_headers(t_tok)).status_code == 404


def test_student_cannot_see_reference_answer_or_rubric(client):
    t_tok, _ = register_and_token(client, full_name="Teacher S", email="ts@college.edu", role="teacher")
    s_tok, _ = register_and_token(client, full_name="Student S", email="ss@college.edu", role="student")

    exam = client.post("/exams", json=_exam_payload(), headers=auth_headers(t_tok)).json()
    eid = exam["id"]
    client.post(
        "/questions",
        json={
            "exam_id": eid,
            "question_number": "Q1",
            "description": "What is DBMS?",
            "max_marks": 10,
            "reference_answer": "SECRET TEACHER ANSWER",
            "evaluation_rubric": {"Definition": 5, "Features": 5},
            "keywords": ["secret_kw"],
        },
        headers=auth_headers(t_tok),
    )

    t_exam = client.get(f"/exams/{eid}", headers=auth_headers(t_tok)).json()
    s_exam = client.get(f"/exams/{eid}", headers=auth_headers(s_tok)).json()
    assert t_exam["questions"][0]["reference_answer"] == "SECRET TEACHER ANSWER"
    assert s_exam["questions"][0]["reference_answer"] == ""
    assert s_exam["questions"][0]["evaluation_rubric"] == {}
    assert s_exam["questions"][0]["keywords"] == []
