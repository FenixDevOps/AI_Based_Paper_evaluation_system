"""Unit tests for Phase 2 accuracy testing, QWK, paraphrase consistency, and sheet import."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from evaluation.phase2_analysis import (
    apply_human_grading_sheet,
    compute_metrics_summary,
    compute_paraphrase_consistency,
    compute_qwk,
    export_human_grading_sheet,
    load_phase2_dataset,
)


class TestPhase2Metrics:
    def test_qwk_perfect_agreement(self):
        y = np.array([0.0, 2.5, 5.0, 7.5, 10.0])
        assert compute_qwk(y, y, step=0.5, max_marks=10.0) == pytest.approx(1.0)

    def test_paraphrase_consistency_metrics(self):
        df = pd.DataFrame(
            [
                {"id": "A1", "student_label": "S1", "question_id": "Q1", "equivalence_group": "G1", "ai_marks": 8.5, "human_marks": 9.0},
                {"id": "A2", "student_label": "S2", "question_id": "Q1", "equivalence_group": "G1", "ai_marks": 8.0, "human_marks": 9.0},
                {"id": "A3", "student_label": "S3", "question_id": "Q1", "equivalence_group": "G1", "ai_marks": 8.5, "human_marks": 8.5},
                {"id": "A4", "student_label": "S4", "question_id": "Q1", "equivalence_group": "", "ai_marks": 2.0, "human_marks": 2.0},
            ]
        )
        res = compute_paraphrase_consistency(df)
        assert res["groups_tested"] == 1
        assert res["pairs_tested"] == 3
        assert res["max_abs_pair_diff"] == pytest.approx(0.5)
        assert res["pairs_within_0_5_pct"] == pytest.approx(100.0)

    def test_metrics_summary_fields(self):
        df = pd.DataFrame(
            [
                {"id": "1", "category": "correct", "human_marks": 8.0, "ai_marks": 8.0, "requires_manual_review": False},
                {"id": "2", "category": "partial", "human_marks": 7.0, "ai_marks": 6.5, "requires_manual_review": False},
                {"id": "3", "category": "partial", "human_marks": 5.0, "ai_marks": 5.5, "requires_manual_review": False},
                {"id": "4", "category": "correct", "human_marks": 9.0, "ai_marks": 8.5, "requires_manual_review": False},
                {"id": "5", "category": "incorrect", "human_marks": 3.0, "ai_marks": 3.0, "requires_manual_review": True},
            ]
        )
        s = compute_metrics_summary(df, max_marks=10.0)
        assert s["mae"] == pytest.approx(0.3)
        assert s["pearson_correlation"] > 0.95
        assert s["agreement"]["within_0_5_marks_pct"] == pytest.approx(100.0)
        assert s["quadratic_weighted_kappa"] > 0.85
        assert "per_category" in s

    def test_load_phase2_rubric_dataset_structure(self):
        path = Path("datasets/phase2_rubric_dataset.json")
        if not path.exists():
            pytest.skip("phase2_rubric_dataset.json not generated")
        payload, records = load_phase2_dataset(path)
        assert len(records) == 200
        assert payload["question_count"] == 10
        assert sum(1 for r in records if r["split"] == "dev") == 120
        assert sum(1 for r in records if r["split"] == "test") == 80
        assert len({r["id"] for r in records}) == 200

    def test_human_grading_sheet_export_and_apply(self, tmp_path: Path):
        src = Path("datasets/phase2_rubric_dataset.json")
        if not src.exists():
            pytest.skip("phase2_rubric_dataset.json not generated")
        csv_path = export_human_grading_sheet(src, tmp_path / "sheet.csv")
        assert csv_path.exists()
        sheet = pd.read_csv(csv_path)
        assert len(sheet) == 200
        sheet.loc[0, "actual_human_marks"] = 7.5
        sheet.to_csv(csv_path, index=False)

        _, records = load_phase2_dataset(src)
        updated, count = apply_human_grading_sheet(records, csv_path)
        assert count == 1
        assert updated[0]["human_marks"] == pytest.approx(7.5)
        assert updated[0]["label_source"] == "actual_human_evaluator_csv"
