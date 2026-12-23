"""Unit tests for ocr.answer_extraction and ocr.text_postprocessor."""

from ocr.answer_extraction import PageTextInput, separate_questions_and_answers
from ocr.text_postprocessor import clean_ocr_text


class TestTextPostprocessor:
    def test_cleans_whitespace_and_preserves_math_and_tech(self):
        raw = "Q 1 : Explain   O(n log n)  and  C++  .\r\n\r\n\r\nManage-\nment of TCP/IP  with x >= 0 and a^2 + b^2 = c^2.\n___\n"
        res = clean_ocr_text(raw)
        assert res.raw_text == raw
        assert "Q1:" in res.cleaned_text
        assert "O(n log n)" in res.cleaned_text
        assert "C++" in res.cleaned_text
        assert "Management" in res.cleaned_text
        assert "TCP/IP" in res.cleaned_text
        assert "a^2 + b^2 = c^2" in res.cleaned_text
        assert "___" not in res.cleaned_text


class TestAnswerExtraction:
    def test_q_prefix_multiline_separation(self):
        text = """Q1: Explain DBMS.

Answer: DBMS is software used to manage
and organize databases.

Q2: Explain normalization.

Answer: Normalization is a database
design technique used to reduce redundancy."""
        res = separate_questions_and_answers(text)
        assert res.total_questions == 2
        assert res.questions[0].question_number == "Q1"
        assert res.questions[0].question_text == "Explain DBMS."
        assert res.questions[0].answer_text == "DBMS is software used to manage and organize databases."
        assert res.questions[1].question_number == "Q2"
        assert "reduce redundancy" in res.questions[1].answer_text
        assert res.requires_manual_review is False

    def test_question_word_and_numeric_formats(self):
        t1 = "Question 1: What is Python?\nAnswer: A high-level language.\nQuestion 2: What is SQL?\nAnswer: A query language."
        r1 = separate_questions_and_answers(t1)
        assert r1.total_questions == 2
        assert [q.question_number for q in r1.questions] == ["Q1", "Q2"]

        t2 = "1. Explain stack.\nA stack follows LIFO.\n2. Explain queue.\nA queue follows FIFO."
        r2 = separate_questions_and_answers(t2)
        assert r2.total_questions == 2
        assert [q.question_number for q in r2.questions] == ["Q1", "Q2"]

        t3 = "1) Define OS.\nSoftware managing hardware.\n2) Define DBMS.\nSoftware managing data."
        r3 = separate_questions_and_answers(t3)
        assert r3.total_questions == 2

    def test_missing_question_number_flagged(self):
        text = "DBMS is software that stores and manages records efficiently on disk."
        res = separate_questions_and_answers(text)
        assert res.total_questions == 0
        assert "DBMS is software" in res.unassigned_text
        assert res.ambiguous_structure is True
        assert res.requires_manual_review is True

    def test_empty_answer_flagged(self):
        text = "Q1: Explain DBMS.\n\nQ2: Explain Stack.\nAnswer: Stack follows LIFO."
        res = separate_questions_and_answers(text)
        assert res.total_questions == 2
        assert res.questions[0].is_empty_answer is True
        assert res.questions[1].is_empty_answer is False
        assert res.requires_manual_review is True

    def test_duplicate_question_numbers_preserved_and_flagged(self):
        text = "Q1: First attempt.\nAnswer: First answer.\nQ1: Revised attempt.\nAnswer: Revised answer."
        res = separate_questions_and_answers(text)
        assert res.total_questions == 2
        assert res.questions[0].is_duplicate is False
        assert res.questions[1].is_duplicate is True
        assert res.requires_manual_review is True

    def test_numbered_list_inside_answer_not_split(self):
        text = """Q1: Explain the features of DBMS.
Answer: The main features include:
1. Data storage on disk
2. Data retrieval via queries
3. Data security and access control

Q2: What is a stack?
Answer: A linear LIFO data structure."""
        res = separate_questions_and_answers(text)
        assert res.total_questions == 2
        assert "1. Data storage on disk" in res.questions[0].answer_text
        assert "2. Data retrieval via queries" in res.questions[0].answer_text
        assert "3. Data security and access control" in res.questions[0].answer_text
        assert res.questions[1].question_number == "Q2"

    def test_multipage_consecutive_and_spanning_questions(self):
        pages = [
            PageTextInput(page_number=1, text="Q1: Explain DBMS.\nAnswer: DBMS manages databases."),
            PageTextInput(page_number=2, text="It also provides security and backup.\nQ2: Explain OOP.\nAnswer: Encapsulation and inheritance."),
        ]
        res = separate_questions_and_answers(pages)
        assert res.total_questions == 2
        assert res.questions[0].page_numbers == [1, 2]
        assert "security and backup" in res.questions[0].answer_text
        assert res.questions[1].page_numbers == [2]
