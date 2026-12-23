# AI-Based Intelligent Answer Sheet Evaluation System — Phase 1: AI Evaluation Engine

## 1. Project Overview

This repository contains **Phase 1 (AI Evaluation Engine Development)** of the final-year B.Tech CSE major project: **AI-Based Intelligent Answer Sheet Evaluation System**.

The Phase 1 engine is a standalone, modular, explainable, and testable Python library and command-line tool that evaluates student answers against teacher-provided reference answers, keywords, concepts, and marking rubrics. All AI inference runs **locally using free, open-source models** with no paid APIs, API keys, or cloud subscriptions.

> **Scope Notice:** Only Phase 1 is implemented in this repository. No frontend, web backend, database, authentication, OCR, PDF/image upload, or cloud deployment code is included.

---

## 2. Problem Statement

Manual evaluation of descriptive exam answers is time-consuming, prone to evaluator fatigue, and susceptible to inconsistency. Simple string-matching scripts fail when students express valid answers using different wording, while naive semantic-similarity formulas (`similarity × max_marks`) over-reward vague paraphrases, keyword stuffing, or contradictory statements.

---

## 3. Objectives (Phase 1)

1. Preprocess student and reference answers without destroying technical terms, numbers, mathematical expressions, or negations.
2. Measure semantic closeness locally with `sentence-transformers/all-MiniLM-L6-v2` (without treating similarity alone as correctness).
3. Perform transparent keyword analysis supporting exact matches, morphological variations, synonyms, fuzzy typo tolerance, and duplicate removal.
4. Evaluate individual teacher-defined concepts with sentence-level evidence, descriptions/aliases, shared-word false-positive guards, and contradiction checks.
5. Calculate explainable, rubric-based partial marks with strict bounds (`0 ≤ marks ≤ max_marks`), decimal support, and safeguards against keyword-only, irrelevant, or contradictory answers.
6. Generate grounded, rule-based feedback highlighting strengths, missing points, deductions, and improvement suggestions.
7. Flag uncertain or conflicting evaluations for manual instructor review via a dedicated evaluation confidence indicator.
8. Validate the engine with automated `pytest` unit/integration tests and benchmark metrics against reference marks.

---

## 4. AI Technologies & Dependencies

| Technology | Role |
|---|---|
| Python 3.12 (compatible with 3.11/3.12) | Main programming language |
| `sentence-transformers` + `all-MiniLM-L6-v2` | Local 384-dim semantic embeddings |
| `torch` (CPU) | Local neural model execution |
| `transformers` | Transformer backbone for embeddings |
| `nltk` | Optional stopwords/stemming/sentence tokenization (with built-in offline fallbacks) |
| `scikit-learn` & `scipy` | MAE, RMSE, Pearson, and Spearman evaluation metrics |
| `numpy` & `pandas` | Vector similarity math and benchmark analysis |
| `pytest` | Automated unit and integration testing |

---

## 5. Architecture & Project Structure

```text
INPUT
  │
  ▼
Text Preprocessing (evaluation/preprocessing.py)
  │  ├── Lightly normalized text ──► Semantic Similarity (evaluation/semantic_similarity.py)
  │  └── Cleaned tokens/stems   ──► Keyword Analysis    (evaluation/keyword_analysis.py)
  │                                       │
  ▼                                       ▼
Concept-Based Evaluation (evaluation/concept_analysis.py)
  │
  ▼
Rubric-Based Mark Calculation (evaluation/marks_calculation.py)
  │
  ▼
Rule-Based Feedback Generation (evaluation/feedback_generator.py)
  │
  ▼
Confidence & Manual-Review Pipeline (evaluation/evaluation_engine.py)
  │
  ▼
Structured Result Dictionary / CLI Report (main.py)
```

### Directory Layout

```text
├── evaluation/
│   ├── __init__.py               # Public package exports
│   ├── config.py                 # Central thresholds, weights, synonyms & antonym rules
│   ├── preprocessing.py          # Dual-representation text preprocessing
│   ├── semantic_similarity.py    # Cached local all-MiniLM-L6-v2 similarity engine
│   ├── keyword_analysis.py       # Exact/stem/synonym/fuzzy keyword analysis
│   ├── concept_analysis.py       # Concept-level matching & contradiction detection
│   ├── marks_calculation.py      # Explainable rubric-based partial marking
│   ├── feedback_generator.py     # Evidence-grounded rule-based feedback
│   ├── evaluation_engine.py      # Main pipeline orchestrator (evaluate_answer)
│   └── benchmark.py              # Benchmark metrics (MAE, RMSE, Pearson, Spearman)
├── models/                       # Optional local model cache directory
├── datasets/
│   ├── sample_answers.json       # Interactive/CLI sample questions
│   └── evaluation_dataset.json   # 12-sample curated benchmark dataset
├── tests/
│   ├── test_preprocessing.py
│   ├── test_semantic_similarity.py
│   ├── test_keyword_analysis.py
│   ├── test_concept_analysis.py
│   ├── test_marks_calculation.py
│   └── test_evaluation_engine.py # Covers all 15 required test scenarios + schema
│   └── test_feedback_generator.py
├── results/                      # Saved benchmark outputs (JSON/CSV)
├── main.py                       # Command-line interface
├── requirements.txt
├── README.md
└── .gitignore
```

---

## 6. Installation & Model Setup (Windows)

```powershell
# 1. Create and activate a virtual environment (recommended)
python -m venv .venv
.venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt
```

### Environment Notes

- **Local TensorFlow Avoidance:** `evaluation/semantic_similarity.py` automatically sets `USE_TF=0`, `USE_TORCH=1`, and `TRANSFORMERS_NO_TF=1` before importing `sentence_transformers`, ensuring PyTorch-only execution, faster startup, and avoiding conflicts if an unrelated TensorFlow/protobuf version is installed globally.
- **NLTK Offline Resilience:** If NLTK `punkt`/`stopwords` corpora are unavailable or inaccessible, `preprocessing.py` transparently falls back to deterministic built-in sentence splitting, stopwords, and suffix normalization.

### Model Download & Caching

On first run, `sentence-transformers/all-MiniLM-L6-v2` (~90 MB) is downloaded from Hugging Face and cached locally in the standard cache (`%USERPROFILE%\.cache\huggingface\hub\`). Subsequent runs reuse the local cache automatically without re-downloading.

To pre-download the model once:

```powershell
python -c "import os; os.environ['USE_TF']='0'; os.environ['TRANSFORMERS_NO_TF']='1'; from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"
```

If you populate the project's `models/` directory with model files, `SemanticSimilarityEngine` automatically detects and prefers it.

If the primary model cannot be downloaded, the engine logs a warning and falls back to the lighter open-source model `sentence-transformers/paraphrase-MiniLM-L3-v2`.

---

## 7. How to Run

### Interactive CLI Mode

```powershell
python main.py
```

Options:
1. Evaluate a custom answer interactively (question, reference answer, student answer, max marks, rubric criteria, optional keywords/concepts).
2. Load and evaluate sample questions from `datasets/sample_answers.json`.
3. Run benchmark metrics against `datasets/evaluation_dataset.json`.
4. Exit.

### Non-Interactive CLI Commands

```powershell
# Evaluate all sample questions in datasets/sample_answers.json
python main.py --all-samples --sample datasets/sample_answers.json

# Run benchmark evaluation and save JSON/CSV reports to results/
python main.py --benchmark datasets/evaluation_dataset.json --tolerance 1.0
```

### Programmatic Usage

```python
from evaluation import evaluate_answer

result = evaluate_answer(
    question="Explain DBMS and its main features with an example.",
    reference_answer="A Database Management System (DBMS) is software used to store, retrieve, secure, and manage data. For example, MySQL.",
    student_answer="DBMS is software used to store and manage information. It helps users retrieve data.",
    rubric={"Definition": 2, "Explanation": 3, "Important concepts": 3, "Example": 2},
    max_marks=10,
    keywords=["Data storage", "Data retrieval", "Data security", "Data management"],
    concepts=[
        {"name": "Database definition", "description": "Software used to define and manage databases."},
        {"name": "Data storage", "description": "Storing structured data reliably."},
        {"name": "Data retrieval", "description": "Retrieving and querying stored data."},
        {"name": "Data security", "description": "Protecting data via authentication and encryption."},
        {"name": "Data management", "description": "Maintaining consistency and reducing redundancy."},
        {"name": "Example", "description": "Concrete example such as MySQL or PostgreSQL."},
    ],
)
print(result["total_marks"], "/", result["maximum_marks"])
```

---

## 8. Example Input & Actual Output

Sample `Q1` from `datasets/sample_answers.json`:

- **Question:** `Explain DBMS and its main features with an example.`
- **Student Answer:** `DBMS is software used to store and manage information. It helps users retrieve data easily when needed.`
- **Rubric:** Definition (2), Explanation (3), Important concepts (3), Example (2) — Total: 10

Actual CLI output:

```text
Question             : Explain DBMS and its main features with an example.
Maximum Marks        : 10.0
Semantic Similarity  : 0.8847 (0.00 - 1.00)

--- KEYWORD ANALYSIS ---
Coverage             : 75.0%
Matched Keywords     : Data storage, Data retrieval, Data management
Missing Keywords     : Data security

--- CONCEPT ANALYSIS ---
Coverage             : 75.0%
Covered Concepts     : Database definition, Data storage, Data retrieval, Data management
Partially Covered    : Example
Missing Concepts     : Data security

--- RUBRIC-WISE MARKS ---
  Definition            :  1.77 / 2.00
  Explanation           :  2.20 / 3.00
  Important concepts    :  2.23 / 3.00
  Example               :  1.22 / 2.00
------------------------------------------------------------------------
TOTAL MARKS          : 7.42 / 10.00
PERCENTAGE           : 74.20%
EVALUATION CONFIDENCE: 0.92 (not similarity)
MANUAL REVIEW NEEDED : NO

--- FEEDBACK ---
  * Your answer clearly covers Database definition, Data storage, Data retrieval, and Data management.
  * You included relevant terms such as Data storage, Data retrieval, and Data management.
  * You did not sufficiently explain Data security.
  * Important keywords not found: Data security.
  * The following concepts are only partially explained and need more detail: Example.
  * Add clear explanations for Data security.
  * Expand your explanation of Example with concrete details.
```

---

## 9. Module Explanations

- **`evaluation/config.py`**: Central dataclasses (`EngineConfig`, `KeywordConfig`, `ConceptConfig`, `ScoringConfig`, `ReviewConfig`) plus reusable academic/CS synonym groups, antonym pairs, negation tokens, and example discourse markers.
- **`evaluation/preprocessing.py`**: Safe handling of `None`/empty strings, unicode typography normalization, whitespace/punctuation cleanup, math/technical-term preservation (`O(1)`, `C++`, `TCP/IP`, `2NF`, `a^2 + b^2 = c^2`), contraction expansion, sentence splitting (with abbreviation merging), and dual representations (`semantic_text` vs. `content_tokens`).
- **`evaluation/semantic_similarity.py`**: Loads and caches `all-MiniLM-L6-v2` once per process. Supports single comparisons, batch encoding, and similarity matrices clamped consistently to `[0.0, 1.0]`.
- **`evaluation/keyword_analysis.py`**: Deduplicates keywords and matches via exact phrase → stem variation → synonym → fuzzy typo tolerance within sentence boundaries. Prevents shared modifier words (e.g., `"data"`) from falsely matching missing keywords (e.g., `"Data security"`). Detects bare keyword-only answers.
- **`evaluation/concept_analysis.py`**: Evaluates teacher-defined concepts (strings, dicts with descriptions/aliases, or `ConceptDefinition`). Uses batched sentence-level embeddings plus guarded lexical/synonym scoring (requiring stricter semantic thresholds when zero distinguishing terms match), negation/antonym contradiction detection, and verbatim sentence evidence.
- **`evaluation/marks_calculation.py`**: Validates `max_marks`, rubric sums, weight sums, and prevents duplicate concept assignment across criteria. Blends concept, semantic, keyword, and depth/example signals per criterion type. Applies transparent safeguards for empty, irrelevant, zero-keyword/low-concept, keyword-only, ultra-brief, and contradictory answers.
- **`evaluation/feedback_generator.py`**: Pure rule-based feedback generator categorizing strengths, missing points, incomplete explanations, deduction reasons, contradiction warnings, and suggestions strictly from observed evaluation evidence.
- **`evaluation/evaluation_engine.py`**: Orchestrates the full pipeline in `evaluate_answer()`, computes an independent `evaluation_confidence` score, and sets `requires_manual_review` with explicit reasons on empty/unreadable inputs, low evidence, component disagreement, contradictions, or low confidence.
- **`evaluation/benchmark.py`**: Evaluates labeled JSON datasets and writes `results/benchmark_summary.json` and `results/benchmark_predictions.csv`.

---

## 10. Testing

Run the full automated `pytest` suite:

```powershell
python -m pytest -v
```

Latest verified test execution: **72 passed, 0 failed** in 23.29s across all 7 test files:

- `tests/test_preprocessing.py` (15 tests)
- `tests/test_semantic_similarity.py` (10 tests)
- `tests/test_keyword_analysis.py` (10 tests)
- `tests/test_concept_analysis.py` (8 tests)
- `tests/test_marks_calculation.py` (11 tests)
- `tests/test_feedback_generator.py` (2 tests)
- `tests/test_evaluation_engine.py` (16 tests covering all 15 required scenarios plus auto-fallback schema validation)

---

## 11. Benchmark Evaluation Metrics (Preliminary)

> **Important Distinction:** These results were measured on `datasets/evaluation_dataset.json`, a **12-sample curated illustrative dataset** with manually assigned reference marks across correct, partially correct, semantically equivalent, incomplete, keyword-only, incorrect, and irrelevant answers. **They are preliminary results, NOT a large-scale human-graded exam benchmark.**

Command:

```powershell
python main.py --benchmark datasets/evaluation_dataset.json --tolerance 1.0
```

| Metric | Value |
|---|---|
| Sample Count | 12 |
| Model | `sentence-transformers/all-MiniLM-L6-v2` |
| Mean Absolute Error (MAE) | `0.7492` |
| Root Mean Squared Error (RMSE) | `0.9688` |
| Pearson Correlation | `0.9740` |
| Spearman Correlation | `0.9965` |
| Agreement within ±1.0 mark | `58.33%` (7/12) |
| Flagged for Manual Review | `5 / 12` |

Generated files:
- `results/benchmark_summary.json`
- `results/benchmark_predictions.csv`

---

## 12. Current Limitations (Phase 1)

1. **Small Curated Benchmark:** The 12-sample dataset verifies pipeline behavior and rough calibration, not production grading accuracy across real student exams or multiple subjects.
2. **Short General-Purpose Embeddings:** `all-MiniLM-L6-v2` is fast and lightweight on CPU, but can occasionally assign elevated cosine similarity to topically related yet incomplete or incorrect sentences (for example, marking the `"Example"` concept as partially covered on `Q1` even without a concrete example name, or scoring `0.67` on an incorrect sentence that repeats `"DBMS"`). The engine mitigates this with concept/keyword guards and manual-review flags, but human oversight remains important.
3. **Rule-Based Contradiction Detection:** Negation/antonym checks catch explicit flips (e.g., `"not high-level"`, `"FIFO"` vs. `"LIFO"`), but cannot detect every subtle logical or mathematical fallacy.
4. **Domain Synonyms:** Built-in synonyms cover common academic and CS terminology; specialized subjects (physics, chemistry, law, medicine) benefit from supplying teacher-defined `aliases` and `custom_synonyms`.
5. **No Mathematical Equivalence Solver:** Mathematical tokens such as `O(1)` and `a^2 + b^2 = c^2` are preserved during preprocessing, but symbolic algebraic equivalence checking is out of scope for Phase 1.
6. **Rule-Based Feedback:** Feedback is transparent and grounded without hallucinations, though less stylistically varied than generative models.


---

## 13. Phase 2 — AI Accuracy Testing (Completed)

See the full methodology, tables, paraphrase consistency suite, 4-model comparison, error analysis, and readiness assessment in [PHASE2_REPORT.md](PHASE2_REPORT.md).

- **Datasets:** 200-answer B.Tech CSE rubric dataset (`datasets/phase2_rubric_dataset.json`, 120 dev / 80 held-out test, tagged as `synthetic_rubric_reference` with exportable [datasets/human_grading_sheet.csv](datasets/human_grading_sheet.csv)) + 300-answer real human-graded Mohler ASAG CS benchmark (`datasets/mohler_stratified_300.json`, CC-BY-4.0, two independent human judges).
- **Latest `pytest` Suite:** **79 passed, 0 failed** (`python -m pytest -v`).
- **Final `v3` Results (`all-MiniLM-L6-v2` default vs. Phase 1 baseline):**
  - Rubric All (200): MAE `1.3388` → **`0.9675`**, QWK `0.8023` → **`0.9038`**, Held-Out Test MAE `1.5716` → **`0.9286`**
  - Paraphrase Consistency (100 pairs): MAD `1.6440` → **`0.9134`**, MaxDiff `7.08` → **`3.49`**
  - Mohler Real Human (300, 0–5 scale): Pearson `0.5269` → **`0.5963`** (human-vs-human ceiling: `0.5927`), Spearman `0.5758` → **`0.6271`**, QWK `0.2796` → **`0.3845`**
- **Faster alternative:** `sentence-transformers/paraphrase-MiniLM-L3-v2` (~61 MB) achieved Rubric MAE **`0.8351`** / QWK **`0.9253`** (`Mohler r=0.5806`).

```powershell
python run_phase2.py --mode baseline --tag v3_all-MiniLM-L6-v2 --model sentence-transformers/all-MiniLM-L6-v2
python run_phase2.py --mode models --tag v2
python run_phase2.py --mode baseline --tag human_verified --human-sheet datasets/human_grading_sheet.csv
```
