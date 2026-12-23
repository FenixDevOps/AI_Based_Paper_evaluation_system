"""End-to-end integration tests wiring real Phase 3 OCR + real Phase 1 AI engine + DB + RBAC."""

import pymupdf

from backend.tests.conftest import auth_headers, register_and_token


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 80), text, fontsize=12)
    data = doc.tobytes()
    doc.close()
    return data


def test_full_real_ocr_and_ai_evaluation_and_teacher_modification(client):
    # 1. Register teacher & student
    t_tok, _ = register_and_token(client, full_name="Dr. Nair", email="nair@college.edu", role="teacher")
    s_tok, _ = register_and_token(client, full_name="Aarav", email="aarav@college.edu", role="student")

    # 2. Teacher creates exam + 2 questions
    exam = client.post(
        "/exams",
        json={
            "code": "CS301",
            "title": "DBMS Integration Test Exam",
            "subject": "DBMS",
            "exam_date": "2026-12-28",
            "status": "active",
        },
        headers=auth_headers(t_tok),
    ).json()
    eid = exam["id"]

    client.post(
        "/questions",
        json={
            "exam_id": eid,
            "question_number": "Q1",
            "description": "Explain DBMS and its main features with an example.",
            "max_marks": 10,
            "reference_answer": (
                "A Database Management System (DBMS) is software used to define, store, "
                "retrieve, secure, and manage structured data efficiently. "
                "For example, MySQL and PostgreSQL are widely used DBMS tools."
            ),
            "evaluation_rubric": {
                "Definition": 2,
                "Explanation": 3,
                "Important concepts": 3,
                "Example": 2,
            },
            "keywords": ["Data storage", "Data retrieval", "Data security", "Data management"],
        },
        headers=auth_headers(t_tok),
    )
    q2 = client.post(
        "/questions",
        json={
            "exam_id": eid,
            "question_number": "Q2",
            "description": "Explain the Stack data structure.",
            "max_marks": 5,
            "reference_answer": (
                "A stack is a linear data structure following the LIFO principle "
                "with push, pop, and peek operations running in O(1) time."
            ),
            "evaluation_rubric": {"Definition": 2, "Explanation": 3},
            "keywords": ["LIFO", "push", "pop", "O(1)"],
        },
        headers=auth_headers(t_tok),
    ).json()

    # 3. Student uploads real digital PDF (Q1 complete, Q2 empty/missing -> tests partial + review flag!)
    pdf_bytes = _make_pdf_bytes(
        "Q1: Explain DBMS.\n"
        "Answer: A DBMS is software used for reliable data storage, fast data retrieval "
        "through queries, strong data security using access control, and organized data management. "
        "For example, MySQL and PostgreSQL are popular DBMS platforms.\n\n"
        "Q2: Explain Stack.\n"
        "Answer: "
    )
    upload = client.post(
        "/upload",
        data={"exam_id": eid},
        files={"file": ("answer_sheet.pdf", pdf_bytes, "application/pdf")},
        headers=auth_headers(s_tok),
    )
    assert upload.status_code == 201
    sub_id = upload.json()["id"]

    # 4. Run REAL Phase 3 OCR + REAL Phase 1 AI evaluation!
    ev = client.post("/evaluate", json={"submission_id": sub_id}, headers=auth_headers(t_tok))
    assert ev.status_code == 200, ev.text
    res = ev.json()
    res_id = res["id"]

    assert res["max_marks"] == 15.0
    assert 0.0 <= res["total_marks"] <= 15.0
    assert res["ai_total_marks"] == res["total_marks"]
    assert res["ocr_confidence"] == 1.0  # embedded digital PDF text
    assert len(res["question_wise_marks"]) == 2
    q1_eval = res["question_wise_marks"][0]
    q2_eval = res["question_wise_marks"][1]
    assert q1_eval["awarded_marks"] >= 7.0  # strong DBMS answer
    assert q2_eval["awarded_marks"] == 0.0  # empty answer MUST score 0
    assert res["requires_manual_review"] is True  # empty Q2 flagged!

    # 5. Student CANNOT view unapproved provisional AI results OR modify marks
    assert client.get(f"/results/{res_id}", headers=auth_headers(s_tok)).status_code == 403
    assert client.get("/results", headers=auth_headers(s_tok)).json() == []
    assert (
        client.put(
            f"/results/{res_id}",
            json={"approval_status": "approved"},
            headers=auth_headers(s_tok),
        ).status_code
        == 403
    )

    # 6. Teacher modifies Q2 marks & approves; original_ai_marks preserved + audit recorded!
    orig_ai_total = res["ai_total_marks"]
    mod = client.put(
        f"/results/{res_id}",
        json={
            "question_marks": [{"question_id": q2["id"], "awarded_marks": 1.0, "teacher_note": "Partial credit on oral check."}],
            "teacher_comment": "Reviewed and approved.",
            "approval_status": "approved",
        },
        headers=auth_headers(t_tok),
    )
    assert mod.status_code == 200, mod.text
    updated = mod.json()
    assert updated["ai_total_marks"] == orig_ai_total  # preserved!
    assert updated["total_marks"] == round(orig_ai_total + 1.0, 2)
    assert updated["approval_status"] == "approved"
    assert updated["question_wise_marks"][1]["original_ai_marks"] == 0.0
    assert updated["question_wise_marks"][1]["awarded_marks"] == 1.0
    assert len(updated["audit_history"]) >= 2

    # 6b. Now that teacher APPROVED, student can view final approved result!
    s_final = client.get(f"/results/{res_id}", headers=auth_headers(s_tok))
    assert s_final.status_code == 200
    assert s_final.json()["total_marks"] == updated["total_marks"]
    assert len(client.get("/results", headers=auth_headers(s_tok)).json()) == 1

    # 7. Reject out-of-range marks
    bad_mod = client.put(
        f"/results/{res_id}",
        json={"question_marks": [{"question_id": q2["id"], "awarded_marks": 99.0}]},
        headers=auth_headers(t_tok),
    )
    assert bad_mod.status_code == 400

    # 8. ON DELETE RESTRICT prevents deleting exam with evaluation history (HTTP 409)
    del_resp = client.delete(f"/exams/{eid}", headers=auth_headers(t_tok))
    assert del_resp.status_code == 409
