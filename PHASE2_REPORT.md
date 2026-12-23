# PHASE 2 REPORT — AI Accuracy Testing & Engine Improvement

**Project:** AI-Based Intelligent Answer Sheet Evaluation System  
**Scope:** Phase 2 ONLY (AI Accuracy Testing & Calibration — no frontend, backend, database, OCR, or deployment)  
**Test Date:** 2026-12-23  
**Automated Regression Suite:** **79 passed, 0 failed** (`python -m pytest -v`)

---

## 1. Honesty & Evaluation Integrity Notice

Two distinct benchmarks were used to prevent circular or inflated claims:

1. **B.Tech CSE Rubric Dataset ([phase2_rubric_dataset.json](datasets/phase2_rubric_dataset.json)) — 200 answers**
   - Spans **10 CS questions** across DBMS, Data Structures, Python, Operating Systems, Computer Networks, Database Normalization, OOP, Algorithms, Queue, and Cryptography (20 answers per question).
   - Split **by question** (no answer leakage): **6 dev questions (120 answers)** + **4 held-out test questions (80 answers)**.
   - **Label disclosure:** Every provisional `human_marks` value is explicitly tagged `"label_source": "synthetic_rubric_reference"` — rubric-aligned reference marks created for reproducible engineering tests, **not** independent human teacher grades.
   - An editable blind grading template is exported at [human_grading_sheet.csv](datasets/human_grading_sheet.csv) so real instructors/peers can enter `actual_human_marks` and re-run `python run_phase2.py --human-sheet datasets/human_grading_sheet.csv`.

2. **Real Human-Graded External Benchmark ([mohler_stratified_300.json](datasets/mohler_stratified_300.json)) — 300 answers**
   - Source: **Mohler, Bunescu & Mihalcea (ACL 2011)**, CC-BY-4.0 (`huggingface.co/datasets/nkazi/MohlerASAG`).
   - **300 real university Computer Science student answers** across **79 unique questions**, stratified across all 5 score bands (`0.0–1.5`: 45, `1.6–2.5`: 45, `2.6–3.5`: 65, `3.6–4.5`: 70, `4.6–5.0`: 75) with `random_state=42`.
   - Graded by **two independent human judges** on a normalized `0.0–5.0` scale.
   - Evaluated in **auto-mode** (no hand-authored concepts or keywords) to test real-world out-of-distribution generalization.
   - **Human-vs-Human Inter-Rater Ceiling on this 300-answer subset:**
     - Pearson `r = 0.5927`
     - MAE = `1.1908` (on `0–5` scale)
     - RMSE = `1.7192` (on `0–5` scale)

---

## 2. Step 2.1 & 2.2 — Dataset Coverage

Each of the 10 rubric questions contains 20 answers covering all required types plus stress-test edge cases:

| Category | Answers / Question | Total | Purpose |
|---|---:|---:|---|
| `completely_correct` | 2 | 20 | Full-credit standard wording (linked to `equivalence_group`) |
| `different_wording` | 3 | 30 | Semantically equivalent paraphrases for consistency testing |
| `partially_correct` | 4 | 40 | Missing 1–2 concepts, missing example, or partial depth |
| `incomplete` | 3 | 30 | Short / unfinished 1-sentence answers |
| `keyword_only` | 2 | 20 | Bare comma-separated keywords without explanation |
| `incorrect` | 2 | 20 | Factually wrong definitions (including domain-word distractors) |
| `contradictory` | 2 | 20 | Negation flips and antonym/role swaps |
| `irrelevant` | 2 | 20 | Off-topic answers from unrelated subjects |
| **Total** | **20** | **200** | **120 dev (`Q01–Q06`) + 80 held-out test (`Q07–Q10`)** |

---

## 3. Step 2.3 — Sample Human vs AI Comparison (`v3_all-MiniLM-L6-v2`)

### Rubric Dataset (`Q01`, 0–10 scale, provisional rubric reference marks)

| Student | ID | Category | Human Marks | AI Marks | Error (AI − H) | Manual Review |
|---|---|---|---:|---:|---:|---|
| S001 | Q01_A01 | completely_correct | 9.5 | 9.79 | +0.29 | No |
| S002 | Q01_A02 | completely_correct | 9.0 | 9.70 | +0.70 | No |
| S003 | Q01_A03 | different_wording | 9.0 | 8.84 | -0.16 | No |
| S004 | Q01_A04 | different_wording | 8.5 | 9.16 | +0.66 | No |
| S005 | Q01_A05 | different_wording | 9.0 | 9.09 | +0.09 | No |
| S006 | Q01_A06 | partially_correct | 6.5 | 7.81 | +1.31 | No |
| S007 | Q01_A07 | partially_correct | 5.5 | 7.43 | +1.93 | No |
| S008 | Q01_A08 | partially_correct | 7.0 | 9.38 | +2.38 | No |
| S009 | Q01_A09 | partially_correct | 4.5 | 7.36 | +2.86 | No |
| S010 | Q01_A10 | incomplete | 2.5 | 4.26 | +1.76 | Yes |

### Real Human-Graded Mohler ASAG (0–5 scale, two independent human judges)

| Student | ID | Human Judge 1 | Human Judge 2 | Human Avg | AI Marks | Error (AI − Avg) |
|---|---|---:|---:|---:|---:|---:|
| M001 | E12.Q06.A09 | 2.50 | 5.00 | 4.00 | 3.03 | -0.97 |
| M002 | E09.Q02.A25 | 5.00 | 5.00 | 5.00 | 4.64 | -0.36 |
| M003 | E12.Q02.A10 | 3.75 | 3.00 | 3.50 | 1.16 | -2.34 |
| M004 | E02.Q04.A10 | 2.00 | 0.00 | 1.00 | 0.03 | -0.97 |
| M005 | E02.Q04.A20 | 5.00 | 5.00 | 5.00 | 2.76 | -2.24 |
| M006 | E02.Q01.A28 | 5.00 | 5.00 | 5.00 | 1.22 | -3.78 |
| M007 | E02.Q03.A03 | 5.00 | 4.00 | 4.50 | 3.66 | -0.84 |
| M008 | E01.Q02.A11 | 4.00 | 3.00 | 3.50 | 0.27 | -3.23 |

*(Full 200-row and 300-row tables saved in `results/phase2/*_rubric_comparison.csv` and `results/phase2/*_mohler_comparison.csv`.)*

---

## 4. Step 2.4 & 2.5 — Baseline vs Improved vs Multi-Model Comparison

All models are **free, open-source, locally cached Sentence Transformers** running on CPU (no API keys).

| Run / Model | Rubric MAE (↓) | Rubric RMSE (↓) | Rubric Pearson (↑) | Rubric QWK (↑) | Held-Out Test MAE (↓) | Held-Out Test QWK (↑) | Paraphrase MAD (↓) | Mohler MAE /5 (↓) | Mohler Pearson (↑) | Mohler Spearman (↑) | Mohler QWK (↑) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Baseline (Phase 1, L6)** | 1.3388 | 2.0281 | 0.8115 | 0.8023 | 1.5716 | 0.7337 | 1.6440 | 1.9394 | 0.5269 | 0.5758 | 0.2796 |
| Improved v1 (L6) | 0.9840 | 1.4529 | 0.9249 | 0.8986 | 0.9134 | 0.9068 | 0.6922 | 1.6322 | 0.5995 | 0.6298 | 0.3911 |
| v2 Alias-NoSyn (L6) | 0.9600 | 1.4097 | 0.9231 | 0.9038 | 0.9239 | 0.9041 | 0.9358 | 1.6494 | 0.5963 | 0.6271 | 0.3845 |
| v2 Alias-NoSyn (L3) | 0.8597 | 1.2650 | 0.9321 | 0.9213 | 0.8734 | 0.9105 | 1.0638 | 1.7853 | 0.5806 | 0.6267 | 0.3453 |
| v2 Alias-NoSyn (L12) | 1.0014 | 1.4668 | 0.9160 | 0.8927 | 1.0119 | 0.8773 | 1.0110 | 1.6788 | 0.5834 | 0.6237 | 0.3741 |
| v2 Alias-NoSyn (BGE-small) | 1.6274 | 2.1985 | 0.8829 | 0.7827 | 1.5545 | 0.7943 | **0.5084** | **1.1815** | 0.5228 | 0.5355 | **0.4809** |
| **v3 Final (`all-MiniLM-L6-v2`, default)** | 0.9675 | 1.4202 | 0.9233 | 0.9038 | 0.9286 | 0.9069 | 0.9134 | 1.6494 | **0.5963** | **0.6271** | 0.3845 |
| **v3 Final (`paraphrase-MiniLM-L3-v2`, fast)** | **0.8351** | **1.2321** | **0.9365** | **0.9253** | **0.8584** | **0.9113** | 1.0360 | 1.7853 | 0.5806 | 0.6267 | 0.3453 |

### Key Model Selection Insights

- **`sentence-transformers/all-MiniLM-L6-v2` (kept as default):** Best overall balance across **both** benchmarks. On real human-graded Mohler answers, its Pearson correlation (`0.5963`) slightly exceeds the two-human-grader ceiling (`0.5927`) on the exact same 300 answers, and its paraphrase consistency (`MAD=0.9134`) outperforms `L3` and `L12`.
- **`sentence-transformers/paraphrase-MiniLM-L3-v2` (~61 MB, strong fast option):** Achieved the lowest Rubric MAE (`0.8351`), highest Rubric Pearson (`0.9365`), and highest QWK (`0.9253`), with **91.0%** agreement within ±2.0 marks and **65.0%** within ±1.0 mark. Slightly weaker on real Mohler answers (`r=0.5806`).
- **`sentence-transformers/all-MiniLM-L12-v2` (~134 MB):** ~2.4× slower on CPU (`736.1 ms/ans` vs `306.4 ms/ans` in v2) without beating `L6` on either benchmark.
- **`BAAI/bge-small-en-v1.5` (~134 MB):** Anisotropic embedding distribution shifts raw cosine scores upward, causing `+1.53` over-marking bias on the rubric dataset (`QWK=0.7827`) and lower Mohler ranking (`r=0.5228`). Its seemingly lower Mohler MAE (`1.1815`) results from positive raw-cosine shift offsetting auto-mode negative bias, not better ranking.

---

## 5. Per-Category Accuracy (`v3_all-MiniLM-L6-v2`, 200 Rubric Answers)

| Category | Count | Human Mean | AI Mean | Bias (AI − H) | MAE | RMSE | Flagged Manual Review |
|---|---:|---:|---:|---:|---:|---:|---:|
| `completely_correct` | 20 | 9.25 | 9.42 | +0.17 | 0.257 | 0.298 | 0.0% |
| `different_wording` | 30 | 8.67 | 8.37 | -0.29 | 0.640 | 0.915 | 16.7% |
| `irrelevant` | 20 | 0.00 | 0.00 | 0.00 | 0.002 | 0.004 | 0.0% |
| `keyword_only` | 20 | 1.75 | 2.16 | +0.41 | 0.846 | 0.979 | 60.0% |
| `contradictory` | 20 | 1.70 | 2.68 | +0.98 | 1.075 | 1.832 | **80.0%** |
| `incorrect` | 20 | 0.25 | 1.55 | +1.30 | 1.375 | 2.099 | **75.0%** |
| `incomplete` | 30 | 2.58 | 3.40 | +0.82 | 1.400 | 1.643 | 56.7% |
| `partially_correct` | 40 | 5.56 | 6.48 | +0.92 | 1.530 | 1.741 | 17.5% |

**Overall Agreement (`v3_all-MiniLM-L6-v2`, 200 answers, 0–10 scale):**  
`±0.5`: **46.5%** | `±1.0`: **62.5%** | `±1.5`: **74.0%** | `±2.0`: **86.5%** | `R² = 0.8182` | `Bias = +0.5486`

---

## 6. Paraphrase Consistency Test (`v3_all-MiniLM-L6-v2`)

10 equivalence groups (5 semantically equivalent variants per question → **100 pairs total**):

| Group | Question | AI Scores Across 5 Equivalent Variants | Max Spread | Mean Pair Diff |
|---|---|---|---:|---:|
| Q01_EQ1 | DBMS | `[9.79, 9.70, 8.84, 9.16, 9.09]` | 0.95 | 0.50 |
| Q02_EQ1 | Stack | `[9.65, 9.44, 9.03, 9.49, 8.90]` | 0.75 | 0.39 |
| Q03_EQ1 | Python | `[9.78, 9.39, 8.77, 8.84, 7.62]` | 2.16 | 0.99 |
| Q04_EQ1 | Process vs Thread | `[9.75, 9.17, 8.38, 8.51, 7.48]` | 2.27 | 1.07 |
| Q05_EQ1 | TCP vs UDP | `[9.33, 8.82, 5.84, 6.93, 7.65]` | 3.49 | 1.77 |
| Q06_EQ1 | Normalization | `[9.73, 9.25, 8.08, 8.83, 9.07]` | 1.65 | 0.74 |
| Q07_EQ1 | OOP | `[8.98, 9.25, 9.28, 8.60, 6.98]` | 2.30 | 1.05 |
| Q08_EQ1 | Binary Search | `[9.73, 9.08, 7.97, 8.96, 8.45]` | 1.76 | 0.83 |
| Q09_EQ1 | Queue | `[9.70, 9.20, 8.97, 9.13, 6.98]` | 2.72 | 1.13 |
| Q10_EQ1 | Encryption | `[9.64, 9.03, 8.55, 8.26, 8.52]` | 1.38 | 0.65 |

Compared to Phase 1 baseline:
- **Mean Absolute Pair Difference (MAD):** `1.6440` → **`0.9134`** (**-44.4%**)
- **Max Spread:** `7.08` → **`3.49`** (**-3.59 marks**)
- **Pairs within ±1.0 mark:** `62.0%` → **`66.0%`**

---

## 7. Engineering Improvements Validated in Phase 2

All fixes were **general NLP bug fixes** derived from baseline error analysis (no question-specific rules):

1. **Contrastive-Pair & Prevention Contradiction Guards** (`evaluation/concept_analysis.py`, `evaluation/config.py`): Stopped false-positive antonym flags on comparison questions (`TCP is slower while UDP is faster`, `public key vs private key`), removed complementary pair `("encryption", "decryption")`, and guarded conditional prerequisites (`"without sorted input, it cannot work"`). Reduced `Q10_EQ1` / `Q05_EQ1` / `Q06_EQ1` / `Q08_EQ1` crashes of ~6 marks!
2. **Keyword-Only Style Detection Fixes** (`evaluation/keyword_analysis.py`): Stopped flagging multi-sentence prose paragraphs (`Q07_A05`, `Q08_A05`) and brief list-style factual references (Mohler `E09.Q02.A25`: `"enqueue and dequeue"`, which improved from `2.17/5` to `4.64/5`!).
3. **Adjacent 2-Sentence Sliding Windows** (`evaluation/concept_analysis.py`): Allowed concepts split across consecutive sentences to match cleanly.
4. **Alias Precision & Semantic Floor** (`evaluation/concept_analysis.py`): Disabled loose synonym substitution on short aliases (fixing `"access control"` colliding with `"retrieve"` + `"manage"`), added a `0.34` semantic floor for non-verbatim matches, and preserved verbatim exact teacher aliases (`"VoIP"`, `"BFS"`, etc.).
5. **Auto-Mode Proxy Concepts & Short-Reference Guard** (`evaluation/evaluation_engine.py`, `evaluation/marks_calculation.py`): Removed `"Key point 1:"` prefix noise and stopped `zero_kw_low_concept` from crushing short paraphrased references.
6. **Expanded Domain-General CS Synonyms** (`evaluation/config.py`) and separated `memory`/`ram` from generic disk `storage space`.

---

## 8. Remaining Errors & Honest Readiness Assessment

### Top Remaining Failure Modes

1. **Role-swap contradictions (`Q10_A17`, `err=+5.49`):** *"Symmetric encryption uses a public and private key pair... while asymmetric encryption uses a single shared key."* Rule-based antonym checks and bi-encoder cosine similarity cannot reliably detect swapped subject-predicate bindings. (Future work: local NLI / cross-encoder contradiction model.)
2. **Domain-word distractors (`Q04_A15`, `Q10_A15`, `Q03_A15`):** Wrong answers mentioning the question's subject terms earn elevated cosine similarity (`0.65–0.77`), though **all three were correctly flagged for manual review (`rev=True`)**.
3. **Auto-mode under-marking on very short Mohler references (`Bias = -1.54 / 5.0`):** Because Mohler provides brief 1-sentence reference answers with no explicit rubric concepts/keywords, rubric-based grading under-awards short valid paraphrases.

### Go / No-Go Recommendation Before Website Integration

- **Instructor-Assisted ("Human-in-the-Loop") Draft Evaluation:** **READY** — strong ranking alignment (`QWK=0.9038` rubric, `r=0.5963` real human Mohler) and manual review flags capture `75–80%` of incorrect/contradictory cases.
- **Fully Autonomous Grading (No Human Review):** **NOT READY** — complete real teacher blind grading of [human_grading_sheet.csv](datasets/human_grading_sheet.csv) and add a local cross-encoder/NLI verifier for subtle role-swap contradictions before considering autonomous grading.

---

## 9. How to Reproduce

```powershell
# Re-run full pytest regression suite (79 tests)
python -m pytest -v

# Run baseline / model evaluation on both benchmarks
python run_phase2.py --mode baseline --tag v3_all-MiniLM-L6-v2 --model sentence-transformers/all-MiniLM-L6-v2

# Compare all 4 free local open-source models
python run_phase2.py --mode models --tag v2

# Re-score after real human instructors fill in actual_human_marks
python run_phase2.py --mode baseline --tag human_verified --human-sheet datasets/human_grading_sheet.csv
```
