"""Phase 2 accuracy testing, paraphrase consistency, and error analysis utilities.

Supports:
- Standard regression & correlation metrics (MAE, RMSE, Bias, R², Pearson, Spearman)
- Inter-rater agreement metrics (tolerance bands ±0.5/±1.0/±1.5/±2.0, ±10%, QWK)
- Paraphrase / equivalent-wording consistency analysis across equivalence groups
- Per-category accuracy breakdowns and worst-error diagnostics
- Exporting/importing CSV grading sheets for real human evaluators
- Question-grouped train/dev/test splits to prevent question leakage during tuning
"""

from __future__ import annotations

import csv
import json
import time
from itertools import combinations
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr
from sklearn.metrics import (
    cohen_kappa_score,
    mean_absolute_error,
    r2_score,
    root_mean_squared_error,
)

from evaluation.config import EngineConfig
from evaluation.evaluation_engine import evaluate_answer
from evaluation.semantic_similarity import SemanticSimilarityEngine


def _safe_stat(func: object, y_true: np.ndarray, y_pred: np.ndarray) -> Tuple[Optional[float], Optional[float]]:
    """Compute (statistic, p_value) safely for correlation functions."""
    if len(y_true) < 2:
        return None, None
    if float(np.std(y_true)) == 0.0 or float(np.std(y_pred)) == 0.0:
        return None, None
    res = func(y_true, y_pred)  # type: ignore[operator]
    stat = float(res.statistic if hasattr(res, "statistic") else res[0])
    pval = float(res.pvalue if hasattr(res, "pvalue") else res[1])
    if np.isnan(stat):
        return None, None
    return round(stat, 4), round(pval, 6) if not np.isnan(pval) else None


def compute_qwk(y_true: np.ndarray, y_pred: np.ndarray, step: float = 0.5, max_marks: float = 10.0) -> Optional[float]:
    """Compute Quadratic Weighted Kappa on discretized mark bins."""
    if len(y_true) < 2:
        return None
    bins_true = np.rint(np.clip(y_true, 0.0, max_marks) / step).astype(int)
    bins_pred = np.rint(np.clip(y_pred, 0.0, max_marks) / step).astype(int)
    if len(set(bins_true)) < 2 and len(set(bins_pred)) < 2:
        return None
    try:
        kappa = float(cohen_kappa_score(bins_true, bins_pred, weights="quadratic"))
        return None if np.isnan(kappa) else round(kappa, 4)
    except Exception:
        return None


def compute_paraphrase_consistency(df: pd.DataFrame) -> Dict[str, object]:
    """Measure mark consistency among equivalent answers written differently."""
    if "equivalence_group" not in df.columns:
        return {"groups_tested": 0, "pairs_tested": 0}

    valid = df[df["equivalence_group"].notna() & (df["equivalence_group"].astype(str).str.strip() != "")]
    if valid.empty:
        return {"groups_tested": 0, "pairs_tested": 0}

    pair_diffs: List[float] = []
    group_rows: List[Dict[str, object]] = []

    for gid, grp in valid.groupby("equivalence_group"):
        if len(grp) < 2:
            continue
        scores = grp["ai_marks"].to_numpy(dtype=float)
        human_scores = grp["human_marks"].to_numpy(dtype=float)
        labels = grp["student_label"].tolist() if "student_label" in grp.columns else grp["id"].tolist()
        local_diffs = [abs(a - b) for a, b in combinations(scores, 2)]
        pair_diffs.extend(local_diffs)
        group_rows.append(
            {
                "equivalence_group": str(gid),
                "question_id": str(grp["question_id"].iloc[0]) if "question_id" in grp.columns else "",
                "variant_count": len(grp),
                "variants": ", ".join(str(x) for x in labels),
                "ai_scores": [round(float(x), 2) for x in scores],
                "human_scores": [round(float(x), 2) for x in human_scores],
                "ai_max_spread": round(float(scores.max() - scores.min()), 2),
                "ai_mean_abs_pair_diff": round(float(np.mean(local_diffs)), 4),
            }
        )

    if not pair_diffs:
        return {"groups_tested": 0, "pairs_tested": 0, "groups": []}

    diffs_arr = np.asarray(pair_diffs, dtype=float)
    return {
        "groups_tested": len(group_rows),
        "pairs_tested": len(pair_diffs),
        "mean_abs_pair_diff": round(float(np.mean(diffs_arr)), 4),
        "median_abs_pair_diff": round(float(np.median(diffs_arr)), 4),
        "max_abs_pair_diff": round(float(np.max(diffs_arr)), 4),
        "pairs_within_0_5_pct": round(float(np.mean(diffs_arr <= 0.5) * 100.0), 2),
        "pairs_within_1_0_pct": round(float(np.mean(diffs_arr <= 1.0) * 100.0), 2),
        "groups": group_rows,
    }


def compute_metrics_summary(df: pd.DataFrame, max_marks: float = 10.0) -> Dict[str, object]:
    """Compute complete regression, correlation, agreement, and bias metrics."""
    y_true = df["human_marks"].to_numpy(dtype=float)
    y_pred = df["ai_marks"].to_numpy(dtype=float)
    errors = y_pred - y_true
    abs_errors = np.abs(errors)

    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    bias = float(np.mean(errors))
    r2 = float(r2_score(y_true, y_pred)) if len(y_true) >= 2 and float(np.std(y_true)) > 0 else None
    pearson_r, pearson_p = _safe_stat(pearsonr, y_true, y_pred)
    spearman_rho, spearman_p = _safe_stat(spearmanr, y_true, y_pred)
    qwk = compute_qwk(y_true, y_pred, step=0.5 if max_marks <= 5 else 1.0, max_marks=max_marks)

    agreement = {
        "within_0_5_marks_pct": round(float(np.mean(abs_errors <= 0.5) * 100.0), 2),
        "within_1_0_marks_pct": round(float(np.mean(abs_errors <= 1.0) * 100.0), 2),
        "within_1_5_marks_pct": round(float(np.mean(abs_errors <= 1.5) * 100.0), 2),
        "within_2_0_marks_pct": round(float(np.mean(abs_errors <= 2.0) * 100.0), 2),
        "within_10_pct_scale_pct": round(float(np.mean(abs_errors <= 0.10 * max_marks) * 100.0), 2),
    }

    # Normalized metrics on 0-100 percentage scale for cross-dataset comparability
    y_true_pct = (y_true / max_marks) * 100.0
    y_pred_pct = (y_pred / max_marks) * 100.0
    mae_pct = float(mean_absolute_error(y_true_pct, y_pred_pct))
    rmse_pct = float(root_mean_squared_error(y_true_pct, y_pred_pct))

    per_category: Dict[str, Dict[str, object]] = {}
    if "category" in df.columns:
        for cat, grp in df.groupby("category"):
            per_category[str(cat)] = {
                "count": int(len(grp)),
                "human_mean": round(float(grp["human_marks"].mean()), 2),
                "ai_mean": round(float(grp["ai_marks"].mean()), 2),
                "bias": round(float((grp["ai_marks"] - grp["human_marks"]).mean()), 2),
                "mae": round(float((grp["ai_marks"] - grp["human_marks"]).abs().mean()), 3),
                "rmse": round(float(np.sqrt(((grp["ai_marks"] - grp["human_marks"]) ** 2).mean())), 3),
                "manual_review_pct": round(float(grp["requires_manual_review"].mean() * 100.0), 1),
            }

    return {
        "sample_count": int(len(df)),
        "max_marks_scale": float(max_marks),
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "mae_percent_scale": round(mae_pct, 2),
        "rmse_percent_scale": round(rmse_pct, 2),
        "bias_ai_minus_human": round(bias, 4),
        "r2_score": round(r2, 4) if r2 is not None else None,
        "pearson_correlation": pearson_r,
        "pearson_p_value": pearson_p,
        "spearman_correlation": spearman_rho,
        "spearman_p_value": spearman_p,
        "quadratic_weighted_kappa": qwk,
        "agreement": agreement,
        "manual_review_flagged_count": int(df["requires_manual_review"].sum()),
        "manual_review_flagged_pct": round(float(df["requires_manual_review"].mean() * 100.0), 2),
        "per_category": per_category,
        "paraphrase_consistency": compute_paraphrase_consistency(df),
    }


def load_phase2_dataset(dataset_path: str | Path) -> Tuple[Dict[str, object], List[Dict[str, object]]]:
    """Load either a rubric-question dataset or flat sample dataset into records."""
    path = Path(dataset_path)
    payload = json.loads(path.read_text(encoding="utf-8"))

    if "samples" in payload:
        return payload, list(payload["samples"])

    # Structured question-bank format: {"questions": [{..., "answers": [...]}]}
    records: List[Dict[str, object]] = []
    counter = 1
    for q in payload.get("questions", []):
        qid = q["id"]
        for ans in q.get("answers", []):
            records.append(
                {
                    "id": ans.get("id", f"{qid}_A{counter:03d}"),
                    "student_label": ans.get("student_label", f"S{counter:03d}"),
                    "question_id": qid,
                    "subject": q.get("subject", "CS"),
                    "split": q.get("split", "all"),
                    "category": ans["category"],
                    "equivalence_group": ans.get("equivalence_group", ""),
                    "question": q["question"],
                    "reference_answer": q["reference_answer"],
                    "student_answer": ans["student_answer"],
                    "max_marks": q["max_marks"],
                    "rubric": q["rubric"],
                    "keywords": q.get("keywords"),
                    "concepts": q.get("concepts"),
                    "custom_synonyms": q.get("custom_synonyms"),
                    "human_marks": float(ans["human_marks"]),
                    "label_source": ans.get("label_source", payload.get("label_source", "unspecified")),
                }
            )
            counter += 1
    return payload, records


def export_human_grading_sheet(
    dataset_path: str | Path,
    output_csv: str | Path,
) -> Path:
    """Export a clean blind grading CSV template for actual human evaluators."""
    _, records = load_phase2_dataset(dataset_path)
    out = Path(output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "id",
        "student_label",
        "question_id",
        "subject",
        "question",
        "reference_answer",
        "max_marks",
        "rubric_summary",
        "student_answer",
        "provisional_reference_marks",
        "actual_human_marks",
        "evaluator_name",
        "evaluator_notes",
    ]
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            rubric_str = "; ".join(f"{k}: {v}" for k, v in r["rubric"].items())
            writer.writerow(
                {
                    "id": r["id"],
                    "student_label": r["student_label"],
                    "question_id": r["question_id"],
                    "subject": r.get("subject", ""),
                    "question": r["question"],
                    "reference_answer": r["reference_answer"],
                    "max_marks": r["max_marks"],
                    "rubric_summary": rubric_str,
                    "student_answer": r["student_answer"],
                    "provisional_reference_marks": r["human_marks"],
                    "actual_human_marks": "",
                    "evaluator_name": "",
                    "evaluator_notes": "",
                }
            )
    return out


def apply_human_grading_sheet(
    records: Sequence[Dict[str, object]],
    grading_csv: str | Path,
) -> Tuple[List[Dict[str, object]], int]:
    """Overlay actual human-awarded marks from a completed grading CSV."""
    sheet_path = Path(grading_csv)
    sheet_df = pd.read_csv(sheet_path)
    overrides: Dict[str, float] = {}
    for _, row in sheet_df.iterrows():
        val = row.get("actual_human_marks")
        if pd.notna(val) and str(val).strip() != "":
            overrides[str(row["id"])] = float(val)

    updated: List[Dict[str, object]] = []
    replaced = 0
    for r in records:
        copy = dict(r)
        rid = str(r["id"])
        if rid in overrides:
            copy["human_marks"] = overrides[rid]
            copy["label_source"] = "actual_human_evaluator_csv"
            replaced += 1
        updated.append(copy)
    return updated, replaced


def evaluate_records(
    records: Sequence[Dict[str, object]],
    *,
    config: Optional[EngineConfig] = None,
    engine: Optional[SemanticSimilarityEngine] = None,
    model_name: Optional[str] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Run evaluate_answer across a list of dataset records and score metrics."""
    cfg = config or (EngineConfig(model_name=model_name) if model_name else EngineConfig())
    active_engine = engine or SemanticSimilarityEngine(model_name=cfg.model_name)

    start = time.perf_counter()
    rows: List[Dict[str, object]] = []

    for r in records:
        res = evaluate_answer(
            question=r["question"],  # type: ignore[arg-type]
            reference_answer=r["reference_answer"],  # type: ignore[arg-type]
            student_answer=r["student_answer"],  # type: ignore[arg-type]
            rubric=r["rubric"],  # type: ignore[arg-type]
            max_marks=r["max_marks"],  # type: ignore[arg-type]
            concepts=r.get("concepts"),  # type: ignore[arg-type]
            keywords=r.get("keywords"),  # type: ignore[arg-type]
            custom_synonyms=r.get("custom_synonyms"),  # type: ignore[arg-type]
            config=cfg,
            engine=active_engine,
        )
        human = float(r["human_marks"])  # type: ignore[arg-type]
        ai = float(res["total_marks"])  # type: ignore[arg-type]
        err = ai - human
        abs_err = abs(err)
        rows.append(
            {
                "id": r["id"],
                "student_label": r.get("student_label", r["id"]),
                "question_id": r.get("question_id", ""),
                "subject": r.get("subject", ""),
                "split": r.get("split", "all"),
                "category": r.get("category", "unspecified"),
                "equivalence_group": r.get("equivalence_group", ""),
                "label_source": r.get("label_source", ""),
                "max_marks": float(r["max_marks"]),  # type: ignore[arg-type]
                "human_marks": human,
                "ai_marks": ai,
                "error": round(err, 2),
                "abs_error": round(abs_err, 2),
                "within_0_5": abs_err <= 0.5,
                "within_1_0": abs_err <= 1.0,
                "within_1_5": abs_err <= 1.5,
                "semantic_similarity": res["semantic_similarity"],
                "keyword_coverage": res["keyword_analysis"]["coverage"],  # type: ignore[index]
                "concept_coverage": res["concept_analysis"]["coverage"],  # type: ignore[index]
                "contradiction_detected": res["concept_analysis"]["contradiction_detected"],  # type: ignore[index]
                "evaluation_confidence": res["evaluation_confidence"],
                "requires_manual_review": res["requires_manual_review"],
                "manual_review_reasons": "; ".join(res["manual_review_reasons"]),  # type: ignore[arg-type]
                "score_grader_1": r.get("score_grader_1"),
                "score_grader_2": r.get("score_grader_2"),
            }
        )

    elapsed = round(time.perf_counter() - start, 2)
    df = pd.DataFrame(rows)
    max_marks = float(df["max_marks"].max()) if not df.empty else 10.0
    summary = compute_metrics_summary(df, max_marks=max_marks)
    summary["model_used"] = active_engine.active_model_name
    summary["runtime_seconds"] = elapsed
    summary["avg_ms_per_answer"] = round((elapsed / max(1, len(df))) * 1000.0, 1)
    return df, summary


def find_worst_errors(df: pd.DataFrame, top_n: int = 12) -> List[Dict[str, object]]:
    """Return the top N highest-error predictions for qualitative debugging."""
    worst = df.sort_values("abs_error", ascending=False).head(top_n)
    cols = [
        "id",
        "student_label",
        "question_id",
        "category",
        "human_marks",
        "ai_marks",
        "error",
        "semantic_similarity",
        "keyword_coverage",
        "concept_coverage",
        "contradiction_detected",
        "requires_manual_review",
    ]
    return worst[[c for c in cols if c in worst.columns]].to_dict(orient="records")
