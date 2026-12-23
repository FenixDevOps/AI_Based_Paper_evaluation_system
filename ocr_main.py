"""Command-line interface for the standalone Phase 3 OCR Engine.

Usage:
    python ocr_main.py
    python ocr_main.py --input test_documents/pdfs/sample_digital.pdf
    python ocr_main.py --input test_documents/images/sample_clear.png --output ocr_results/out.json
    python ocr_main.py --input test_documents/pdfs/sample_scanned.pdf --dpi 200 --force-ocr
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Dict

from ocr.image_processing import ImageProcessingError, PreprocessConfig
from ocr.ocr_engine import AnswerSheetOCR, OCREngineError, run_ocr_pipeline
from ocr.pdf_processor import PDFProcessingError

DEFAULT_OUTPUT_DIR = Path("ocr_results")


def _divider(char: str = "=", width: int = 72) -> None:
    print(char * width)


def display_ocr_report(result: Dict[str, object]) -> None:
    """Print a clean human-readable OCR and Q&A extraction report."""
    _divider("=")
    print("ANSWER SHEET OCR EXTRACTION REPORT (PHASE 3)")
    _divider("=")
    print(f"Document             : {result['source_path']}")
    print(f"File Type            : {str(result['file_type']).upper()}")
    print(f"Pages                : {result['page_count']}")
    print(f"Languages            : {', '.join(result['languages'])}")  # type: ignore[arg-type]
    print(f"Status               : {result['status']}")
    print(f"Overall Confidence   : {result['overall_confidence']:.4f}")
    print(f"Processing Time      : {result['total_processing_time_seconds']:.3f}s")
    print(f"Manual Review Needed : {'YES' if result['requires_manual_review'] else 'NO'}")

    reasons = result.get("manual_review_reasons", [])
    if reasons:
        print("\n--- MANUAL REVIEW WARNINGS ---")
        for reason in reasons:  # type: ignore[union-attr]
            print(f"  ! {reason}")

    print("\n--- EXTRACTED TEXT (CLEANED) ---")
    cleaned = str(result.get("cleaned_text", "")).strip()
    print(cleaned if cleaned else "(No readable text extracted)")

    print(f"\n--- QUESTION-WISE SEPARATION ({result['total_questions']} detected) ---")
    questions = result.get("questions", [])
    if not questions:
        print("  No structured questions detected.")
    for q in questions:  # type: ignore[union-attr]
        pages_str = ", ".join(str(p) for p in q.get("page_numbers", []))
        print(f"\n  [{q['question_number']}] (Page(s): {pages_str})")
        if q.get("question_text"):
            print(f"    Question : {q['question_text']}")
        print(f"    Answer   : {q['answer_text'] if q['answer_text'] else '(EMPTY ANSWER)'}")
        if q.get("warnings"):
            for w in q["warnings"]:
                print(f"    Warning  : {w}")

    unassigned = str(result.get("unassigned_text", "")).strip()
    if unassigned:
        print("\n--- UNASSIGNED TEXT ---")
        print(unassigned)

    _divider("=")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Standalone Phase 3 Answer Sheet OCR CLI (EasyOCR + OpenCV + PyMuPDF)"
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="Path to input JPG, JPEG, PNG, or PDF answer sheet.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path for exported JSON output (default: ocr_results/<stem>_ocr.json).",
    )
    parser.add_argument(
        "--lang",
        nargs="+",
        default=["en"],
        help="EasyOCR language code(s), e.g., --lang en (default: en).",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=200,
        help="PDF rendering DPI for scanned pages (default: 200).",
    )
    parser.add_argument(
        "--force-ocr",
        action="store_true",
        help="Force image OCR even on PDF pages with selectable embedded text.",
    )
    parser.add_argument(
        "--no-preprocess",
        action="store_true",
        help="Skip image preprocessing and feed original image directly to OCR.",
    )
    parser.add_argument(
        "--threshold",
        choices=["none", "adaptive", "otsu"],
        default="none",
        help="Optional binarization mode (default: none to preserve handwriting).",
    )
    parser.add_argument(
        "--gpu",
        action="store_true",
        help="Enable GPU acceleration if CUDA is available (default: CPU).",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not write JSON output file.",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s | %(name)s | %(message)s",
    )

    doc_path = args.input
    if doc_path is None:
        raw = input("Enter path to answer sheet (JPG, JPEG, PNG, or PDF): ").strip().strip('"')
        if not raw:
            print("[Error] No document path provided.")
            return
        doc_path = Path(raw)

    preprocess_cfg = PreprocessConfig(threshold_mode=args.threshold)
    engine = AnswerSheetOCR(
        languages=args.lang,
        gpu=args.gpu,
        pdf_dpi=args.dpi,
        preprocess_config=preprocess_cfg,
    )

    try:
        result = run_ocr_pipeline(
            document_path=doc_path,
            ocr_engine=engine,
            use_preprocessing=(not args.no_preprocess),
            dpi=args.dpi,
            force_ocr=args.force_ocr,
        )
    except (ImageProcessingError, PDFProcessingError, OCREngineError, ValueError) as exc:
        print(f"\n[OCR Error] {exc}")
        raise SystemExit(1)

    display_ocr_report(result)

    if not args.no_save:
        out_path = args.output
        if out_path is None:
            DEFAULT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            out_path = DEFAULT_OUTPUT_DIR / f"{doc_path.stem}_ocr.json"
        else:
            out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\n[Success] Structured JSON exported to: {out_path}")


if __name__ == "__main__":
    main()
