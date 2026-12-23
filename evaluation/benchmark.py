"""Benchmark and performance evaluation utilities for Phase 1.

Compares AI-assigned marks against human-assigned reference marks on JSON
datasets and computes standard regression and agreement metrics:
- Mean Absolute Error (MAE)
- Root Mean Squared Error (RMSE)
- Pearson correlation coefficient
- Spearman rank correlation coefficient
- Agreement rate within a configurable mark tolerance
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from evaluation.config import EngineConfig
from evaluation.evaluation_engine import evaluate_answer
from evaluation.semantic_similarity import SemanticSimilarityEngine


def _safe_correlation(
    func: object,
    y_true: np.ndarray,
    y_pred: np.ndarray,
) -> Optional[float]:
    """Compute correlation safely, returning None for constant/tiny arrays."""
    if len(y_true) < 2:
        return None
    if float(np.std(y_true)) == 0.0 or float(np.std(y_pred)) == 0.0:
        return None
    res = func(y_true, y_pred)  # type: ignore[operator]
    stat = float(res.statistic if hasattr(res, "statistic") else res[0])
    if np.isnan(stat):
        return None
    return round(stat, 4)


def run_benchmark(
    dataset_path: str | Path,
    tolerance_marks: float = 1.0,
    output_dir: Optional[str | Path] = None,
    config: Optional[EngineConfig] = None,
    engine: Optional[SemanticSimilarityEngine] = None,
) -> Tuple[Dict[str, object], pd.DataFrame]:
    """Run the AI evaluation engine on a labeled JSON benchmark dataset.

    Explicitly marks results as preliminary when sample size is small (< 30).
    """
    path = Path(dataset_path)
    if not path.exists():
        raise FileNotFoundError(f"Evaluation dataset not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        payload = json.load(f)

    records = payload.get("samples", payload) if isinstance(payload, dict) else payload
    if not isinstance(records, list) or not records:
        raise ValueError("Dataset must contain a non-empty list of evaluation samples.")

    cfg = config or EngineConfig()
    rows: List[Dict[str, object]] = []

    for idx, sample in enumerate(records, start=1):
        result = evaluate_answer(
            question=sample["question"],
            reference_answer=sample["reference_answer"],
            student_answer=sample["student_answer"],
            rubric=sample["rubric"],
            max_marks=sample["max_marks"],
            concepts=sample.get("concepts"),
            keywords=sample.get("keywords"),
            custom_synonyms=sample.get("custom_synonyms"),
            config=cfg,
            engine=engine,
        )
        human_marks = float(sample["human_marks"])
        ai_marks = float(result["total_marks"])
        abs_error = abs(ai_marks - human_marks)
        rows.append(
            {
                "id": sample.get("id", f"S{idx:02d}"),
                "category": sample.get("category", "unspecified"),
                "max_marks": float(sample["max_marks"]),
                "human_marks": human_marks,
                "ai_marks": ai_marks,
                "error": round(ai_marks - human_marks, 2),
                "abs_error": round(abs_error, 2),
                "within_tolerance": abs_error <= tolerance_marks,
                "semantic_similarity": result["semantic_similarity"],
                "keyword_coverage": result["keyword_analysis"]["coverage"],  # type: ignore[index]
                "concept_coverage": result["concept_analysis"]["coverage"],  # type: ignore[index]
                "confidence": result["evaluation_confidence"],
                "requires_manual_review": result["requires_manual_review"],
            }
        )

    df = pd.DataFrame(rows)
    y_true = df["human_marks"].to_numpy(dtype=float)
    y_pred = df["ai_marks"].to_numpy(dtype=float)

    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    pearson_r = _safe_correlation(pearsonr, y_true, y_pred)
    spearman_rho = _safe_correlation(spearmanr, y_true, y_pred)
    agreement_rate = float(df["within_tolerance"].mean())

    n_samples = len(df)
    is_preliminary = n_samples < 30

    per_category = (
        df.groupby("category")[["human_marks", "ai_marks", "abs_error"]]
        .mean()
        .round(2)
        .to_dict(orient="index")
    )

    summary: Dict[str, object] = {
        "dataset_path": str(path),
        "dataset_type": (
            payload.get("dataset_type", "sample_benchmark")
            if isinstance(payload, dict)
            else "sample_benchmark"
        ),
        "sample_count": n_samples,
        "is_preliminary": is_preliminary,
        "preliminary_note": (
            f"PRELIMINARY RESULTS: Evaluated on {n_samples} curated sample answers "
            "(not a large-scale human-graded exam corpus). Larger real-world "
            "validation is required before production grading claims."
            if is_preliminary
            else "Evaluated on >= 30 labeled answers."
        ),
        "model_used": cfg.model_name,
        "tolerance_marks": tolerance_marks,
        "metrics": {
            "mae": round(mae, 4),
            "rmse": round(rmse, 4),
            "pearson_correlation": pearson_r,
            "spearman_correlation": spearman_rho,
            "agreement_within_tolerance_ratio": round(agreement_rate, 4),
            "agreement_within_tolerance_percent": round(agreement_rate * 100.0, 2),
        },
        "manual_review_flagged_count": int(df["requires_manual_review"].sum()),
        "per_category_averages": per_category,
    }

    if output_dir is not None:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        (out_path / "benchmark_summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        df.to_csv(out_path / "benchmark_predictions.csv", index=False)

    return summary, df
