"""OCR performance evaluation utilities (CER, WER, Q-detection, timing).

Measures real execution results against verified ground-truth text in
``test_documents/ground_truth.json``. Never fabricates accuracy scores and
clearly distinguishes synthetic font proxies from real human handwriting.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List

from ocr.ocr_engine import AnswerSheetOCR, run_ocr_pipeline


def _levenshtein(seq_a: list[str] | str, seq_b: list[str] | str) -> int:
    """Compute exact edit distance between two character or word sequences."""
    n, m = len(seq_a), len(seq_b)
    if n == 0:
        return m
    if m == 0:
        return n
    prev = list(range(m + 1))
    for i in range(1, n + 1):
        curr = [i] + [0] * m
        ai = seq_a[i - 1]
        for j in range(1, m + 1):
            cost = 0 if ai == seq_b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[m]


def _normalize_for_metric(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def compute_cer(reference: str, hypothesis: str) -> float:
    """Compute Character Error Rate (edit distance / reference character count)."""
    ref = _normalize_for_metric(reference)
    hyp = _normalize_for_metric(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return round(_levenshtein(ref, hyp) / len(ref), 4)


def compute_wer(reference: str, hypothesis: str) -> float:
    """Compute Word Error Rate (word edit distance / reference word count)."""
    ref_words = _normalize_for_metric(reference).split()
    hyp_words = _normalize_for_metric(hypothesis).split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return round(_levenshtein(ref_words, hyp_words) / len(ref_words), 4)


def run_ocr_benchmark(
    ground_truth_path: str | Path = "test_documents/ground_truth.json",
    output_json: str | Path = "ocr_results/ocr_benchmark_summary.json",
) -> Dict[str, object]:
    """Run EasyOCR pipeline across all sample test documents and compute metrics."""
    gt_path = Path(ground_truth_path)
    gt_map: Dict[str, Dict[str, object]] = json.loads(gt_path.read_text(encoding="utf-8"))

    engine = AnswerSheetOCR(languages=("en",), gpu=False)
    rows: List[Dict[str, object]] = []

    for rel_path, meta in gt_map.items():
        res = run_ocr_pipeline(rel_path, ocr_engine=engine)
        gt_text = str(meta["ground_truth"])
        expected_q = int(meta["expected_questions"])
        hyp_text = str(res["cleaned_text"])
        cer = compute_cer(gt_text, hyp_text)
        wer = compute_wer(gt_text, hyp_text)
        extraction_ok = len(hyp_text.strip()) > 0
        q_ok = int(res["total_questions"]) == expected_q
        non_empty_answers = sum(
            1 for q in res["questions"] if str(q["answer_text"]).strip()  # type: ignore[union-attr]
        )
        seg_ok = q_ok and (non_empty_answers == expected_q)
        pages = int(res["page_count"])
        sec_per_page = round(float(res["total_processing_time_seconds"]) / max(1, pages), 3)

        rows.append(
            {
                "document": rel_path,
                "type": meta["type"],
                "pages": pages,
                "cer": cer,
                "wer": wer,
                "overall_confidence": res["overall_confidence"],
                "extraction_success": extraction_ok,
                "expected_questions": expected_q,
                "detected_questions": res["total_questions"],
                "question_detection_success": q_ok,
                "answer_segmentation_success": seg_ok,
                "processing_time_seconds": res["total_processing_time_seconds"],
                "time_per_page_seconds": sec_per_page,
                "requires_manual_review": res["requires_manual_review"],
            }
        )

    n = len(rows)
    summary: Dict[str, object] = {
        "documents_tested": n,
        "handwriting_note": (
            "Synthetic cursive-font proxy tested here; real scanned human "
            "handwritten answer sheets are still PENDING collection and verification."
        ),
        "mean_cer": round(sum(float(r["cer"]) for r in rows) / max(1, n), 4),
        "mean_wer": round(sum(float(r["wer"]) for r in rows) / max(1, n), 4),
        "text_extraction_success_rate_pct": round(
            sum(1 for r in rows if r["extraction_success"]) / max(1, n) * 100.0, 2
        ),
        "question_detection_success_rate_pct": round(
            sum(1 for r in rows if r["question_detection_success"]) / max(1, n) * 100.0, 2
        ),
        "answer_segmentation_success_rate_pct": round(
            sum(1 for r in rows if r["answer_segmentation_success"]) / max(1, n) * 100.0, 2
        ),
        "avg_time_per_page_seconds": round(
            sum(float(r["time_per_page_seconds"]) for r in rows) / max(1, n), 3
        ),
        "documents": rows,
    }

    out = Path(output_json)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    data = run_ocr_benchmark()
    print(json.dumps(data, indent=2))
