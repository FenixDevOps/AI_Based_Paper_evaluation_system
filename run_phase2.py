"""Phase 2: AI Accuracy Testing, Model Comparison, and Error Analysis Runner.

Usage:
    python run_phase2.py --mode baseline
    python run_phase2.py --mode models
    python run_phase2.py --mode full
    python run_phase2.py --mode full --human-sheet datasets/human_grading_sheet.csv
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

from evaluation.config import EngineConfig
from evaluation.phase2_analysis import (
    apply_human_grading_sheet,
    compute_metrics_summary,
    evaluate_records,
    find_worst_errors,
    load_phase2_dataset,
)
from evaluation.semantic_similarity import SemanticSimilarityEngine

RUBRIC_DATASET = Path("datasets/phase2_rubric_dataset.json")
MOHLER_DATASET = Path("datasets/mohler_stratified_300.json")
OUT_DIR = Path("results/phase2")

CANDIDATE_MODELS: List[str] = [
    "sentence-transformers/all-MiniLM-L6-v2",
    "sentence-transformers/paraphrase-MiniLM-L3-v2",
    "sentence-transformers/all-MiniLM-L12-v2",
    "BAAI/bge-small-en-v1.5",
]


def _print_summary_block(title: str, summary: Dict[str, object]) -> None:
    print("\n" + "=" * 76)
    print(title)
    print("=" * 76)
    print(f"Model                  : {summary.get('model_used')}")
    print(f"Samples                : {summary['sample_count']} (scale 0-{summary['max_marks_scale']})")
    print(f"MAE                    : {summary['mae']:.4f} ({summary['mae_percent_scale']:.2f}% of scale)")
    print(f"RMSE                   : {summary['rmse']:.4f} ({summary['rmse_percent_scale']:.2f}% of scale)")
    print(f"Bias (AI - Human)      : {summary['bias_ai_minus_human']:+.4f}")
    print(f"R² Score               : {summary['r2_score']}")
    print(f"Pearson r (p)          : {summary['pearson_correlation']} (p={summary['pearson_p_value']})")
    print(f"Spearman rho (p)       : {summary['spearman_correlation']} (p={summary['spearman_p_value']})")
    print(f"Quadratic Weighted K   : {summary['quadratic_weighted_kappa']}")
    ag = summary["agreement"]
    assert isinstance(ag, dict)
    print(
        f"Agreement              : ±0.5={ag['within_0_5_marks_pct']:.1f}% | "
        f"±1.0={ag['within_1_0_marks_pct']:.1f}% | "
        f"±1.5={ag['within_1_5_marks_pct']:.1f}% | "
        f"±2.0={ag['within_2_0_marks_pct']:.1f}% | "
        f"±10%scale={ag['within_10_pct_scale_pct']:.1f}%"
    )
    print(
        f"Manual Review Flagged  : {summary['manual_review_flagged_count']} "
        f"({summary['manual_review_flagged_pct']:.1f}%)"
    )
    pc = summary.get("paraphrase_consistency", {})
    if isinstance(pc, dict) and pc.get("pairs_tested", 0) > 0:
        print(
            f"Paraphrase Consistency : {pc['groups_tested']} groups, {pc['pairs_tested']} pairs | "
            f"MAD={pc['mean_abs_pair_diff']:.4f}, MaxDiff={pc['max_abs_pair_diff']:.2f}, "
            f"<=0.5={pc['pairs_within_0_5_pct']:.1f}%, <=1.0={pc['pairs_within_1_0_pct']:.1f}%"
        )
    print(
        f"Runtime                : {summary.get('runtime_seconds')}s "
        f"({summary.get('avg_ms_per_answer')} ms/answer)"
    )


def run_evaluation_suite(
    tag: str,
    model_name: str,
    rubric_records: List[Dict[str, object]],
    mohler_records: List[Dict[str, object]],
    config: Optional[EngineConfig] = None,
) -> Dict[str, object]:
    """Evaluate one model/config on rubric (all/dev/test) and real Mohler-300."""
    cfg = config or EngineConfig(model_name=model_name)
    engine = SemanticSimilarityEngine(model_name=cfg.model_name, fallback_model_name=None)

    df_rubric, sum_rubric_all = evaluate_records(rubric_records, config=cfg, engine=engine)
    df_dev = df_rubric[df_rubric["split"] == "dev"].copy()
    df_test = df_rubric[df_rubric["split"] == "test"].copy()
    sum_dev = compute_metrics_summary(df_dev, max_marks=10.0) if not df_dev.empty else {}
    sum_test = compute_metrics_summary(df_test, max_marks=10.0) if not df_test.empty else {}

    df_mohler, sum_mohler = evaluate_records(mohler_records, config=cfg, engine=engine)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df_rubric.to_csv(OUT_DIR / f"{tag}_rubric_comparison.csv", index=False)
    df_mohler.to_csv(OUT_DIR / f"{tag}_mohler_comparison.csv", index=False)

    payload: Dict[str, object] = {
        "tag": tag,
        "model": model_name,
        "rubric_all_200": sum_rubric_all,
        "rubric_dev_120": sum_dev,
        "rubric_test_80": sum_test,
        "mohler_real_human_300": sum_mohler,
        "worst_rubric_errors": find_worst_errors(df_rubric, top_n=12),
        "worst_mohler_errors": find_worst_errors(df_mohler, top_n=10),
    }
    (OUT_DIR / f"{tag}_summary.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    _print_summary_block(f"[{tag}] RUBRIC DATASET (ALL {len(df_rubric)})", sum_rubric_all)
    if sum_dev:
        print(f"  -> Dev Split  ({sum_dev['sample_count']}): MAE={sum_dev['mae']:.4f}, RMSE={sum_dev['rmse']:.4f}, Pearson={sum_dev['pearson_correlation']}, QWK={sum_dev['quadratic_weighted_kappa']}, ±1.0={sum_dev['agreement']['within_1_0_marks_pct']:.1f}%")
    if sum_test:
        print(f"  -> Test Split ({sum_test['sample_count']}): MAE={sum_test['mae']:.4f}, RMSE={sum_test['rmse']:.4f}, Pearson={sum_test['pearson_correlation']}, QWK={sum_test['quadratic_weighted_kappa']}, ±1.0={sum_test['agreement']['within_1_0_marks_pct']:.1f}%")
    _print_summary_block(f"[{tag}] MOHLER REAL HUMAN-GRADED (300, 0-5 scale)", sum_mohler)
    return payload


def run_model_comparison(
    rubric_records: List[Dict[str, object]],
    mohler_records: List[Dict[str, object]],
    models: List[str],
    prefix: str = "cmp",
) -> pd.DataFrame:
    """Compare multiple free local open-source embedding models."""
    rows: List[Dict[str, object]] = []
    for model_name in models:
        short = model_name.split("/")[-1]
        print(f"\n>>> Benchmarking model: {model_name}")
        res = run_evaluation_suite(
            tag=f"{prefix}_{short}",
            model_name=model_name,
            rubric_records=rubric_records,
            mohler_records=mohler_records,
        )
        ra = res["rubric_all_200"]
        rd = res["rubric_dev_120"]
        rt = res["rubric_test_80"]
        mh = res["mohler_real_human_300"]
        assert isinstance(ra, dict) and isinstance(mh, dict)
        pc = ra.get("paraphrase_consistency", {})
        rows.append(
            {
                "model": short,
                "rubric_mae": ra["mae"],
                "rubric_rmse": ra["rmse"],
                "rubric_pearson": ra["pearson_correlation"],
                "rubric_qwk": ra["quadratic_weighted_kappa"],
                "rubric_within_1_0_pct": ra["agreement"]["within_1_0_marks_pct"],
                "dev_mae": rd.get("mae") if isinstance(rd, dict) else None,
                "test_mae": rt.get("mae") if isinstance(rt, dict) else None,
                "paraphrase_mad": pc.get("mean_abs_pair_diff") if isinstance(pc, dict) else None,
                "paraphrase_within_1_0_pct": pc.get("pairs_within_1_0_pct") if isinstance(pc, dict) else None,
                "mohler_mae_5": mh["mae"],
                "mohler_rmse_5": mh["rmse"],
                "mohler_pearson": mh["pearson_correlation"],
                "mohler_spearman": mh["spearman_correlation"],
                "mohler_qwk": mh["quadratic_weighted_kappa"],
                "avg_ms_answer_rubric": ra["avg_ms_per_answer"],
            }
        )

    cmp_df = pd.DataFrame(rows)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cmp_df.to_csv(OUT_DIR / f"{prefix}_model_comparison.csv", index=False)
    print("\n" + "=" * 76)
    print("MODEL COMPARISON TABLE")
    print("=" * 76)
    print(cmp_df.to_string(index=False))
    return cmp_df


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 2 AI Accuracy Testing Runner")
    parser.add_argument(
        "--mode",
        choices=["baseline", "models", "full"],
        default="baseline",
        help="Run baseline only, multi-model comparison, or full suite.",
    )
    parser.add_argument(
        "--tag",
        default="baseline",
        help="Output tag prefix for saved CSV/JSON reports.",
    )
    parser.add_argument(
        "--model",
        default="sentence-transformers/all-MiniLM-L6-v2",
        help="Primary model for baseline mode.",
    )
    parser.add_argument(
        "--human-sheet",
        type=Path,
        default=None,
        help="Optional completed human_grading_sheet.csv to override provisional marks.",
    )
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s | %(name)s | %(message)s",
    )

    _, rubric_records = load_phase2_dataset(RUBRIC_DATASET)
    _, mohler_records = load_phase2_dataset(MOHLER_DATASET)

    if args.human_sheet:
        rubric_records, replaced = apply_human_grading_sheet(rubric_records, args.human_sheet)
        print(f"Applied {replaced} actual human evaluator mark(s) from {args.human_sheet}.")

    if args.mode == "baseline":
        run_evaluation_suite(args.tag, args.model, rubric_records, mohler_records)
    elif args.mode == "models":
        run_model_comparison(rubric_records, mohler_records, CANDIDATE_MODELS, prefix=args.tag)
    else:
        run_model_comparison(rubric_records, mohler_records, CANDIDATE_MODELS, prefix=args.tag)


if __name__ == "__main__":
    main()
