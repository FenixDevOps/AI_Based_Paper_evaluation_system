"""Unit tests for ocr.pdf_processor."""

from pathlib import Path

import fitz
import pytest
from PIL import Image, ImageDraw, ImageFont

from ocr.pdf_processor import (
    PDFProcessingError,
    get_pdf_page_count,
    process_pdf,
    validate_pdf,
)


def _create_digital_pdf(path: Path, pages: list[str]) -> Path:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 80), text, fontsize=14)
    doc.save(str(path))
    doc.close()
    return path


def _create_scanned_pdf(path: Path, tmp_dir: Path, texts: list[str]) -> Path:
    doc = fitz.open()
    try:
        font = ImageFont.truetype("arial.ttf", 34)
    except OSError:
        font = ImageFont.load_default()
    for i, text in enumerate(texts):
        img = Image.new("RGB", (1000, 400), "white")
        draw = ImageDraw.Draw(img)
        draw.text((40, 80), text, fill="black", font=font)
        img_path = tmp_dir / f"scan_p{i}.png"
        img.save(str(img_path))
        page = doc.new_page(width=595, height=842)
        page.insert_image(fitz.Rect(30, 30, 565, 260), filename=str(img_path))
    doc.save(str(path))
    doc.close()
    return path


class TestPDFProcessing:
    def test_digital_pdf_extracts_embedded_text(self, tmp_path: Path):
        p = _create_digital_pdf(
            tmp_path / "digital.pdf",
            ["Q1: Explain DBMS.\nAnswer: DBMS manages structured data efficiently."],
        )
        assert get_pdf_page_count(p) == 1
        info = process_pdf(p, dpi=150)
        assert info.embedded_text_pages == [1]
        assert info.ocr_required_pages == []
        assert "Explain DBMS" in info.pages[0].text

    def test_scanned_pdf_marked_for_ocr_with_rendered_image(self, tmp_path: Path):
        p = _create_scanned_pdf(
            tmp_path / "scanned.pdf",
            tmp_path,
            ["Q1: Explain DBMS.\nAnswer: DBMS stores and retrieves data."],
        )
        info = process_pdf(p, dpi=150)
        assert info.embedded_text_pages == []
        assert info.ocr_required_pages == [1]
        assert info.pages[0].image is not None
        assert info.pages[0].image.ndim == 3

    def test_multipage_mixed_pdf(self, tmp_path: Path):
        img = Image.new("RGB", (800, 300), "white")
        draw = ImageDraw.Draw(img)
        draw.text((30, 60), "Q2: Scanned page content.", fill="black")
        img_path = tmp_path / "p2.png"
        img.save(str(img_path))

        pdf_path = tmp_path / "mixed.pdf"
        doc = fitz.open()
        p1 = doc.new_page()
        p1.insert_text((50, 80), "Q1: Digital text page.\nAnswer: Direct text extraction works.")
        p2 = doc.new_page()
        p2.insert_image(fitz.Rect(30, 30, 560, 240), filename=str(img_path))
        doc.save(str(pdf_path))
        doc.close()

        info = process_pdf(pdf_path, dpi=150)
        assert info.page_count == 2
        assert info.embedded_text_pages == [1]
        assert info.ocr_required_pages == [2]

    def test_force_ocr_renders_digital_pdf(self, tmp_path: Path):
        p = _create_digital_pdf(tmp_path / "dig_force.pdf", ["Q1: Forced OCR test."])
        info = process_pdf(p, dpi=150, force_ocr=True)
        assert info.ocr_required_pages == [1]
        assert info.pages[0].image is not None

    def test_invalid_pdf_raises(self, tmp_path: Path):
        p = tmp_path / "bad.pdf"
        p.write_bytes(b"corrupted pdf bytes")
        with pytest.raises(PDFProcessingError, match="Corrupted or invalid"):
            validate_pdf(p)

    def test_password_protected_pdf_raises_clear_error(self, tmp_path: Path):
        p = tmp_path / "locked.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((50, 80), "Secret answer sheet")
        doc.save(str(p), encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="secret")
        doc.close()

        with pytest.raises(PDFProcessingError, match="password-protected"):
            validate_pdf(p)

    def test_missing_pdf_raises(self, tmp_path: Path):
        with pytest.raises(PDFProcessingError, match="not found"):
            validate_pdf(tmp_path / "missing.pdf")
