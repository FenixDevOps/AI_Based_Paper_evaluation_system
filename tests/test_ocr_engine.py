"""Integration tests for ocr.ocr_engine covering images, PDFs, blank, low-conf, and pipeline."""

from pathlib import Path

import cv2
import fitz
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from ocr.ocr_engine import (
    AnswerSheetOCR,
    OCRBlock,
    run_ocr_pipeline,
)


@pytest.fixture(scope="module")
def ocr_engine() -> AnswerSheetOCR:
    return AnswerSheetOCR(languages=("en",), gpu=False)


def _make_qa_image(path: Path, lines: list[str], size=(1100, 420), blur=False, angle=0.0):
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 32)
    except OSError:
        font = ImageFont.load_default()
    y = 50
    for ln in lines:
        draw.text((45, y), ln, fill="black", font=font)
        y += 50
    if angle != 0.0:
        img = img.rotate(angle, expand=True, fillcolor="white")
    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    if blur:
        arr = cv2.GaussianBlur(arr, (7, 7), 2.0)
    ok, buf = cv2.imencode(path.suffix, arr)
    assert ok
    path.write_bytes(buf.tobytes())
    return path


class TestAnswerSheetOCR:
    def test_jpg_jpeg_png_extraction(self, ocr_engine: AnswerSheetOCR, tmp_path: Path):
        lines = [
            "Q1: Explain DBMS.",
            "Answer: DBMS manages databases.",
        ]
        for ext in (".jpg", ".jpeg", ".png"):
            p = _make_qa_image(tmp_path / f"qa{ext}", lines)
            res = ocr_engine.extract_text_from_image(p)
            assert res.file_type == "image"
            assert res.page_count == 1
            assert "DBMS" in res.cleaned_text.upper()
            assert res.overall_confidence > 0.50

    def test_digital_pdf_extraction_and_pipeline(self, ocr_engine: AnswerSheetOCR, tmp_path: Path):
        pdf_path = tmp_path / "digital.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text(
            (50, 80),
            "Q1: Explain DBMS.\nAnswer: DBMS is software used to manage databases.\n\nQ2: Define stack.\nAnswer: A stack follows LIFO.",
            fontsize=13,
        )
        doc.save(str(pdf_path))
        doc.close()

        payload = run_ocr_pipeline(pdf_path, ocr_engine=ocr_engine)
        assert payload["file_type"] == "pdf"
        assert payload["total_questions"] == 2
        assert payload["overall_confidence"] == pytest.approx(1.0)
        assert payload["questions"][0]["question_number"] == "Q1"
        assert payload["questions"][1]["question_number"] == "Q2"

    def test_scanned_multipage_pdf_pipeline(self, ocr_engine: AnswerSheetOCR, tmp_path: Path):
        p1 = _make_qa_image(tmp_path / "p1.png", ["Q1: Explain DBMS.", "Answer: DBMS stores data."])
        p2 = _make_qa_image(tmp_path / "p2.png", ["Q2: Explain Stack.", "Answer: Stack follows LIFO."])

        pdf_path = tmp_path / "scanned_multi.pdf"
        doc = fitz.open()
        for img_p in (p1, p2):
            page = doc.new_page(width=595, height=842)
            page.insert_image(fitz.Rect(25, 40, 570, 260), filename=str(img_p))
        doc.save(str(pdf_path))
        doc.close()

        payload = run_ocr_pipeline(pdf_path, ocr_engine=ocr_engine, dpi=150)
        assert payload["page_count"] == 2
        assert payload["total_questions"] >= 2
        assert "DBMS" in payload["cleaned_text"].upper()
        assert "LIFO" in payload["cleaned_text"].upper()

    def test_blank_image_handled_and_flagged(self, ocr_engine: AnswerSheetOCR, tmp_path: Path):
        p = tmp_path / "blank.png"
        ok, buf = cv2.imencode(".png", np.full((400, 600, 3), 255, dtype=np.uint8))
        assert ok
        p.write_bytes(buf.tobytes())
        res = ocr_engine.extract_text_from_image(p)
        assert res.status == "blank"
        assert res.cleaned_text == ""
        assert res.requires_manual_review is True

    def test_low_confidence_ocr_flagged_not_discarded(self, ocr_engine: AnswerSheetOCR):
        from ocr.ocr_engine import DocumentOCRResult, PageOCRResult

        low_block = OCRBlock(text="unclear", page_number=1, confidence=0.22, bbox=[[0, 0], [50, 0], [50, 20], [0, 20]], low_confidence=True)
        page = PageOCRResult(
            page_number=1,
            extraction_method="ocr",
            raw_text="unclear",
            cleaned_text="unclear",
            mean_confidence=0.22,
            min_confidence=0.22,
            max_confidence=0.22,
            low_confidence_blocks=1,
            blocks=[low_block],
            status="low_confidence",
            warnings=["Very low confidence."],
        )
        doc_res = DocumentOCRResult(
            source_path="dummy.png",
            file_type="image",
            page_count=1,
            languages=["en"],
            raw_text="unclear",
            cleaned_text="unclear",
            overall_confidence=0.22,
            pages=[page],
            status="low_confidence",
            requires_manual_review=True,
            warnings=["Very low confidence."],
        )
        scores = ocr_engine.get_confidence_scores(doc_res)
        assert scores["low_confidence_block_count"] == 1
        assert scores["flagged_blocks"][0]["text"] == "unclear"

    def test_reader_initialized_only_once_across_instances(self, ocr_engine: AnswerSheetOCR):
        other = AnswerSheetOCR(languages=("en",), gpu=False)
        assert ocr_engine.initialize_reader() is other.initialize_reader()
