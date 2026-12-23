"""Command-line interface for the Phase 1 AI Answer Evaluation Engine.

Usage:
    python main.py                                    # Interactive menu
    python main.py --sample datasets/sample_answers.json
    python main.py --benchmark datasets/evaluation_dataset.json
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

from evaluation.benchmark import run_benchmark
from evaluation.evaluation_engine import evaluate_answer
from evaluation.marks_calculation import RubricValidationError

DEFAULT_SAMPLES_PATH = Path("datasets/sample_answers.json")
DEFAULT_BENCHMARK_PATH = Path("datasets/evaluation_dataset.json")
DEFAULT_RESULTS_DIR = Path("results")


def _print_divider(char: str = "=", width: int = 72) -> None:
    print(char * width)


def display_evaluation_result(result: Dict[str, object]) -> None:
    """Pretty-print a structured evaluation result in the terminal."""
    _print_divider("=")
    print("AI ANSWER EVALUATION REPORT (PHASE 1)")
    _print_divider("=")
    print(f"Question             : {result['question']}")
    print(f"Maximum Marks        : {result['maximum_marks']}")
    print(f"Semantic Similarity  : {result['semantic_similarity']:.4f} (0.00 - 1.00)")

    kw = result["keyword_analysis"]
    assert isinstance(kw, dict)
    print("\n--- KEYWORD ANALYSIS ---")
    print(f"Coverage             : {kw['coverage'] * 100:.1f}%")
    print(f"Matched Keywords     : {', '.join(kw['matched_keywords']) or 'None'}")
    print(f"Missing Keywords     : {', '.join(kw['missing_keywords']) or 'None'}")
    if kw.get("is_keyword_only_style"):
        print("Style Warning        : Keyword-only answer detected (lacks explanation)")

    ca = result["concept_analysis"]
    assert isinstance(ca, dict)
    print("\n--- CONCEPT ANALYSIS ---")
    print(f"Coverage             : {ca['coverage'] * 100:.1f}%")
    print(f"Covered Concepts     : {', '.join(ca['covered_concepts']) or 'None'}")
    if ca.get("partially_covered_concepts"):
        print(f"Partially Covered    : {', '.join(ca['partially_covered_concepts'])}")
    print(f"Missing Concepts     : {', '.join(ca['missing_concepts']) or 'None'}")
    if ca.get("contradiction_detected"):
        print(f"Contradiction Flag   : YES ({'; '.join(ca.get('contradiction_reasons', []))})")

    print("\n--- RUBRIC-WISE MARKS ---")
    rubric_eval = result["rubric_evaluation"]
    assert isinstance(rubric_eval, dict)
    for cname, scores in rubric_eval.items():
        print(
            f"  {cname:<22}: {scores['awarded_marks']:>5.2f} / {scores['maximum_marks']:<5.2f} "
            f"- {scores['explanation']}"
        )

    _print_divider("-")
    print(f"TOTAL MARKS          : {result['total_marks']:.2f} / {result['maximum_marks']:.2f}")
    print(f"PERCENTAGE           : {result['percentage']:.2f}%")
    print(f"EVALUATION CONFIDENCE: {result['evaluation_confidence']:.2f} (not similarity)")
    review_label = "YES" if result["requires_manual_review"] else "NO"
    print(f"MANUAL REVIEW NEEDED : {review_label}")
    if result.get("manual_review_reasons"):
        for reason in result["manual_review_reasons"]:  # type: ignore[union-attr]
            print(f"  - {reason}")

    print("\n--- FEEDBACK ---")
    feedback = result.get("feedback", [])
    if feedback:
        for msg in feedback:  # type: ignore[union-attr]
            print(f"  * {msg}")
    else:
        print("  * No feedback generated.")

    meta = result.get("metadata", {})
    assert isinstance(meta, dict)
    print(f"\nModel Used           : {meta.get('model_used')}")
    _print_divider("=")


def _prompt_non_empty(prompt: str) -> str:
    while True:
        val = input(prompt).strip()
        if val:
            return val
        print("Please enter a non-empty value.")


def _prompt_multiline(prompt: str) -> str:
    print(f"{prompt} (enter a blank line when finished):")
    lines: List[str] = []
    while True:
        line = input()
        if line == "" and lines:
            break
        if line == "" and not lines:
            # Allow empty student answer cleanly
            break
        lines.append(line)
    return "\n".join(lines).strip()


def run_interactive_evaluation() -> None:
    """Collect question, reference, student answer, and rubric via CLI."""
    print("\n=== Enter Evaluation Details ===")
    question = _prompt_non_empty("Question: ")
    reference_answer = _prompt_non_empty("Reference Answer: ")
    student_answer = input("Student Answer (press Enter for empty answer): ").strip()

    while True:
        raw_max = input("Maximum Marks (e.g. 10): ").strip()
        try:
            max_marks = float(raw_max)
            if max_marks <= 0:
                raise ValueError
            break
        except ValueError:
            print("Enter a positive numeric value for maximum marks.")

    print("Define rubric criteria (must sum to maximum marks).")
    rubric: Dict[str, float] = {}
    while True:
        name = input("  Criterion name (blank to finish): ").strip()
        if not name:
            if not rubric:
                print("  Add at least one rubric criterion.")
                continue
            break
        raw_marks = input(f"  Max marks for '{name}': ").strip()
        try:
            cmarks = float(raw_marks)
            if cmarks <= 0:
                raise ValueError
            rubric[name] = cmarks
            print(f"  Added '{name}': {cmarks} (current sum: {sum(rubric.values()):.2f}/{max_marks:.2f})")
        except ValueError:
            print("  Enter a positive numeric mark value.")

    raw_kw = input("Optional keywords (comma-separated, blank for auto-extract): ").strip()
    keywords = [k.strip() for k in raw_kw.split(",") if k.strip()] if raw_kw else None

    raw_concepts = input("Optional concepts (comma-separated, blank for auto-derive): ").strip()
    concepts = [c.strip() for c in raw_concepts.split(",") if c.strip()] if raw_concepts else None

    try:
        result = evaluate_answer(
            question=question,
            reference_answer=reference_answer,
            student_answer=student_answer,
            rubric=rubric,
            max_marks=max_marks,
            keywords=keywords,
            concepts=concepts,
        )
    except (RubricValidationError, ValueError, TypeError) as exc:
        print(f"\n[Input Validation Error] {exc}")
        return

    display_evaluation_result(result)
    save = input("Save result JSON to results/latest_evaluation.json? (y/N): ").strip().lower()
    if save == "y":
        DEFAULT_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        out_file = DEFAULT_RESULTS_DIR / "latest_evaluation.json"
        out_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"Saved evaluation output to {out_file}")


def run_sample_evaluation(sample_path: Path, sample_index: Optional[int] = None) -> None:
    """Load and evaluate sample questions from a JSON file."""
    if not sample_path.exists():
        print(f"Sample file not found: {sample_path}")
        return

    data = json.loads(sample_path.read_text(encoding="utf-8"))
    questions = data.get("questions", [])
    if not questions:
        print("No sample questions found in JSON file.")
        return

    if sample_index is None:
        print(f"\nAvailable samples in {sample_path}:")
        for idx, q in enumerate(questions, start=1):
            print(f"  {idx}. [{q.get('id', idx)}] {q['question']} (Max: {q['max_marks']})")
        choice = input("Select sample number (or 'all'): ").strip().lower()
        if choice == "all":
            indices = list(range(len(questions)))
        else:
            try:
                sel = int(choice) - 1
                if sel < 0 or sel >= len(questions):
                    raise ValueError
                indices = [sel]
            except ValueError:
                print("Invalid selection.")
                return
    else:
        if sample_index < 0 or sample_index >= len(questions):
            print("Sample index out of range.")
            return
        indices = [sample_index]

    for idx in indices:
        q = questions[idx]
        result = evaluate_answer(
            question=q["question"],
            reference_answer=q["reference_answer"],
            student_answer=q["sample_student_answer"],
            rubric=q["rubric"],
            max_marks=q["max_marks"],
            concepts=q.get("concepts"),
            keywords=q.get("keywords"),
        )
        display_evaluation_result(result)


def run_benchmark_cli(dataset_path: Path, tolerance: float = 1.0) -> None:
    """Run benchmark metrics against reference human marks and print summary."""
    print(f"\nRunning benchmark evaluation on {dataset_path} ...")
    summary, df = run_benchmark(
        dataset_path=dataset_path,
        tolerance_marks=tolerance,
        output_dir=DEFAULT_RESULTS_DIR,
    )
    _print_divider("=")
    print("BENCHMARK EVALUATION SUMMARY")
    _print_divider("=")
    print(summary["preliminary_note"])
    print(f"\nDataset Type : {summary['dataset_type']}")
    print(f"Samples      : {summary['sample_count']}")
    print(f"Model        : {summary['model_used']}")
    print(f"Tolerance    : +/- {summary['tolerance_marks']} marks")

    m = summary["metrics"]
    assert isinstance(m, dict)
    print("\n--- METRICS ---")
    print(f"MAE                     : {m['mae']}")
    print(f"RMSE                    : {m['rmse']}")
    print(f"Pearson Correlation     : {m['pearson_correlation']}")
    print(f"Spearman Correlation    : {m['spearman_correlation']}")
    print(f"Agreement (+/- {tolerance})    : {m['agreement_within_tolerance_percent']:.2f}%")
    print(f"Flagged Manual Review   : {summary['manual_review_flagged_count']} / {summary['sample_count']}")

    print("\n--- SAMPLE-BY-SAMPLE COMPARISON ---")
    print(df[["id", "category", "human_marks", "ai_marks", "error", "semantic_similarity", "concept_coverage", "requires_manual_review"]].to_string(index=False))
    print(f"\nSaved summary to {DEFAULT_RESULTS_DIR / 'benchmark_summary.json'}")
    print(f"Saved details to {DEFAULT_RESULTS_DIR / 'benchmark_predictions.csv'}")
    _print_divider("=")


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="AI-Based Intelligent Answer Sheet Evaluation Engine (Phase 1 CLI)"
    )
    parser.add_argument(
        "--sample",
        type=Path,
        help="Run evaluation on sample questions JSON (e.g. datasets/sample_answers.json).",
    )
    parser.add_argument(
        "--all-samples",
        action="store_true",
        help="Evaluate all samples in --sample (or default sample file) non-interactively.",
    )
    parser.add_argument(
        "--benchmark",
        type=Path,
        help="Run benchmark metrics on a labeled dataset JSON.",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=1.0,
        help="Mark tolerance for agreement rate in benchmark mode (default: 1.0).",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s | %(name)s | %(message)s",
    )

    if args.benchmark:
        run_benchmark_cli(args.benchmark, tolerance=args.tolerance)
        return

    if args.sample or args.all_samples:
        target = args.sample or DEFAULT_SAMPLES_PATH
        if args.all_samples:
            data = json.loads(target.read_text(encoding="utf-8"))
            for idx in range(len(data.get("questions", []))):
                run_sample_evaluation(target, sample_index=idx)
        else:
            run_sample_evaluation(target)
        return

    # Interactive CLI menu
    while True:
        print("\n============================================================")
        print("  AI-Based Answer Sheet Evaluation Engine (Phase 1 CLI)")
        print("============================================================")
        print("  1. Evaluate a custom answer interactively")
        print("  2. Load and evaluate sample questions from JSON")
        print("  3. Run benchmark metrics (AI vs human reference marks)")
        print("  4. Exit")
        choice = input("Select an option (1-4): ").strip()

        if choice == "1":
            run_interactive_evaluation()
        elif choice == "2":
            run_sample_evaluation(DEFAULT_SAMPLES_PATH)
        elif choice == "3":
            run_benchmark_cli(DEFAULT_BENCHMARK_PATH, tolerance=args.tolerance)
        elif choice == "4":
            print("Exiting Phase 1 AI Evaluation Engine.")
            break
        else:
            print("Invalid option. Choose 1, 2, 3, or 4.")


if __name__ == "__main__":
    main()
