# Phase 3: Standalone Answer Sheet OCR System (`README_OCR.md`)

## 1. OCR Module Overview

This documentation covers **Phase 3 (OCR Development)** of the **AI-Based Intelligent Answer Sheet Evaluation System**.

The OCR package (`ocr/`) and CLI (`ocr_main.py`) operate **completely independently** from Phase 1/2 AI grading. They accept PDF, JPG, JPEG, and PNG answer sheets, extract printed text (and experimental handwritten-style text), reconstruct reading order, gently clean formatting artefacts, separate individual questions and answers, and export structured JSON with confidence scores and manual-review warnings.

> **Strict Scope Notice:** Only Phase 3 OCR is documented here. It is **not** connected to the Phase 1 AI evaluation engine, and no frontend, backend, database, authentication, or cloud deployment code is included.

---

## 2. Architecture

```text
PDF / JPG / JPEG / PNG INPUT
          │
          ▼
Document Validation (ocr/image_processing.py, ocr/pdf_processor.py)
          │
          ├── Reliable digital PDF text layer ─────────────────────┐
          │                                                        │
          ▼ (Images / Scanned PDF pages)                           │
Image Preprocessing (resize, deskew, grayscale, denoise, CLAHE,    │
optional sharpen/threshold; retains original fallback)             │
          │                                                        │
          ▼                                                        │
EasyOCR Text Recognition (ocr/ocr_engine.py, English cached CPU)   │
  └── Fallback to original image if processed OCR is weak/empty    │
          │                                                        │
          └──────────────────────┬─────────────────────────────────┘
                                 ▼
                  Text Postprocessing (ocr/text_postprocessor.py)
                                 │
                                 ▼
             Question Detection & Answer Separation (ocr/answer_extraction.py)
                                 │
                                 ▼
            Structured JSON Output + Confidence + Review Warnings
```

---

## 3. Technology Stack

| Technology | Version / Role |
|---|---|
| Python | 3.12.8 (compatible with 3.11/3.12) |
| EasyOCR | `1.7.2` — local English OCR (CRAFT detector + CRNN recognizer) |
| OpenCV (`cv2`) | `4.11.0` — resizing, deskewing, denoising, CLAHE, sharpening, thresholding |
| PyMuPDF (`pymupdf`) | `2.3` — PDF validation, embedded text extraction, page rendering |
| NumPy | `1.26.2` — image array operations |
| Pillow | `10.3.0` — image integrity verification |
| PyTorch | `2.2.2+cpu` — CPU execution (no GPU required) |
| pytest | `8.2.0` — automated unit & integration testing |

No paid APIs, API keys, or cloud OCR services are used.

---

## 4. Installation & Dependencies

```powershell
pip install -r requirements.txt
```

Core Phase 3 packages in `requirements.txt`:

- `easyocr>=1.7.1`
- `opencv-python>=4.9.0`
- `pymupdf>=1.24.0`
- `numpy>=1.26.0,<3.0.0`
- `pillow>=10.0.0`
- `pytest>=8.0.0`

---

## 5. Model Download Information

On first execution, EasyOCR automatically downloads the open-source English detection and recognition weights (`craft_mlt_25k.pth` and `english_g2.pth`) into `%USERPROFILE%\.EasyOCR\model\`. Subsequent runs reuse the cached weights offline.

Additional recognition languages can be configured by passing `--lang en hi` (or `languages=["en", "hi"]` programmatically to `AnswerSheetOCR`).

---

## 6. Image Preprocessing (`ocr/image_processing.py`)

`preprocess_document(image_path, config=None)` applies a configurable, quality-aware pipeline:

1. **Validation & Loading:** Checks existence, extension (`.jpg`, `.jpeg`, `.png`), non-empty size, Pillow integrity (`verify()`), and Windows-Unicode-safe decoding via `np.fromfile` + `cv2.imdecode`.
2. **Quality Assessment:** Detects blank pages (`is_blank`), low resolution (`max(h, w) < 600`), blur (Laplacian variance `< 60`), brightness/contrast, and skew angle.
3. **Aspect-Ratio Resizing:** Downscales oversized scans (`> 2000 px`) with `INTER_AREA` and upscales small scans (`< 600 px`) with `INTER_CUBIC` (capped at `3×`).
4. **Deskewing:** Computes text-line orientation directly from the longest edge of `cv2.boxPoints(minAreaRect)` (OpenCV-version-independent) and corrects small tilts (`0.5°`–`15°`).
5. **Grayscale Conversion:** Converts color pages to single-channel grayscale.
6. **Adaptive Brightness & Noise Reduction:** Brightens dark scans automatically; supports `gaussian`, `median`, `bilateral`, `none`, or quality-aware `auto`.
7. **CLAHE Contrast Enhancement & Conditional Sharpening:** Boosts local contrast on low-contrast pages and applies mild unsharp masking when blur is detected.
8. **Optional Thresholding (`default: "none"`):** Supports `adaptive` and `otsu`, **disabled by default** because binarization can break faint handwritten strokes. The original image is always retained for fallback.

---

## 7. PDF Extraction (`ocr/pdf_processor.py`)

`process_pdf(pdf_path, dpi=200, force_ocr=False)` handles:

- **Validation:** Rejects missing, wrong-extension, empty, corrupted, 0-page, and **password-protected/encrypted** PDFs with clear `PDFProcessingError` messages.
- **Hybrid Page-by-Page Strategy:** Extracts embedded digital text directly using PyMuPDF when reliable (`>= 25` chars on image pages, `>= 40%` alphanumeric ratio, minimal encoding corruption). Scanned or image-only pages are rendered at configurable DPI (`72–600`, default `200`) and routed to EasyOCR. Mixed PDFs (digital + scanned pages) are handled seamlessly.
- **`--force-ocr`:** Forces OCR rendering even on PDFs that already contain selectable text.

---

## 8. OCR Engine (`ocr/ocr_engine.py`)

`AnswerSheetOCR` provides:

- `initialize_reader()` — caches the EasyOCR `Reader` once per `(languages, gpu)` configuration.
- `extract_text_from_image(image_path, use_preprocessing=True, fallback_to_original=True)`
- `extract_text_from_pdf(pdf_path, dpi=None, force_ocr=False)`
- `extract_text(document_path, ...)` — unified dispatcher for JPG, JPEG, PNG, and PDF.
- `get_confidence_scores(result)` — returns overall confidence, per-page stats, and all low-confidence blocks.

Features:
- Groups bounding boxes into top-to-bottom, left-to-right reading order while preserving paragraph gaps.
- Retries OCR on the retained original image when preprocessing produces empty output or mean confidence `< 0.45`.
- Never discards low-confidence text silently; flags uncertain outputs for manual review.

---

## 9. Text Postprocessing (`ocr/text_postprocessor.py`)

`clean_ocr_text(raw_text)` retains `raw_text` alongside `cleaned_text`:

- Normalizes line endings, smart quotes/dashes, redundant spaces, and excessive blank lines.
- Rejoins hyphenated word wraps across line breaks (`manage-\nment` → `management`).
- Removes standalone scanning artefact lines (`___`, `| |`, `~ ~`) and control characters.
- Safe heading normalization (`Q 1:` → `Q1:`; line-start `01: Explain` / `O2: Define` → `Q1: Explain` / `Q2: Define` strictly when followed by punctuation, space, and alphabetic words — never altering decimals or math).
- Strictly preserves technical terminology (`C++`, `TCP/IP`, `2NF`), mathematical expressions (`O(n log n)`, `a^2 + b^2 = c^2`), and paragraph boundaries.

---

## 10. Question Detection & Answer Separation (`ocr/answer_extraction.py`)

`separate_questions_and_answers(pages, raw_extracted_text=None)` supports:

- `Q1:`, `Q2:`, `Q 1:`, `Question 1:`, `Question 2:`, `Ans 1:`
- `1.`, `2.`, `1)`, `2)` (strictly context-aware)

Key safeguards:
- **Embedded List Protection:** Uses dominant-style detection, list-introducer cues (`include:`, `following:`, `are:`, `features:`), and sequence checks so numbered lists inside an answer (e.g., `1. Data storage`, `2. Data retrieval`) stay inside that answer instead of becoming new questions.
- **Multi-Page Continuity:** Questions and multiline answers spanning across pages merge cleanly with `page_numbers` tracking.
- **Edge Cases Flagged (not silently dropped):** Missing question numbers (`unassigned_text`), empty answers (`is_empty_answer`), and duplicate question numbers (both preserved with `is_duplicate: true`).

---

## 11. Running the OCR CLI (`ocr_main.py`)

```powershell
# Interactive mode (prompts for file path)
python ocr_main.py

# Digital or scanned PDF
python ocr_main.py --input test_documents/pdfs/sample_digital.pdf
python ocr_main.py --input test_documents/pdfs/sample_scanned_multipage.pdf --output ocr_results/scanned_out.json

# Image files
python ocr_main.py --input test_documents/images/sample_clear.png

# Optional flags
python ocr_main.py --input sheet.pdf --dpi 250 --force-ocr --threshold adaptive --lang en
```

---

## 12. Example Input & Actual Output

Input: `test_documents/pdfs/sample_scanned_multipage.pdf` (2-page scanned PDF)

Actual `ocr_main.py` output:

```text
Document             : test_documents\pdfs\sample_scanned_multipage.pdf
File Type            : PDF
Pages                : 2
Languages            : en
Status               : ok
Overall Confidence   : 0.8681
Manual Review Needed : NO

--- QUESTION-WISE SEPARATION (3 detected) ---

  [Q1] (Page(s): 1)
    Question : Explain DBMS.
    Answer   : DBMS is software used to manage and organize databases efficiently.

  [Q2] (Page(s): 1)
    Question : Explain normalization:
    Answer   : Normalization is a database design technique used to reduce redundancy:

  [Q3] (Page(s): 2)
    Question : What is a stack?
    Answer   : A stack is a linear data structure that follows the LIFO principle.
```

Structured JSON is written to `ocr_results/sample_scanned_multipage_ocr.json`.

---

## 13. Automated Testing

Run all 32 Phase 3 OCR tests:

```powershell
python -m pytest tests/test_image_processing.py tests/test_pdf_processor.py tests/test_answer_extraction.py tests/test_ocr_engine.py -v
```

Verified result: **32 passed, 0 failed** in `43.48s`:
- `tests/test_image_processing.py` (11 tests)
- `tests/test_pdf_processor.py` (7 tests)
- `tests/test_answer_extraction.py` (8 tests — postprocessing + Q&A extraction)
- `tests/test_ocr_engine.py` (6 tests — JPG/JPEG/PNG, digital PDF, multi-page scanned PDF, blank, low-confidence flagging, singleton caching)

---

## 14. Measured OCR Performance

Run benchmark:

```powershell
python -m ocr.benchmark_ocr
```

Measured across 9 synthetic test documents (saved to `ocr_results/ocr_benchmark_summary.json`):

| Document | Type | Pages | CER (↓) | WER (↓) | Confidence | Q-Detect | Time / Page | Manual Review |
|---|---|---:|---:|---:|---:|---|---:|---|
| `sample_clear.png` | Clear printed | 1 | 0.0050 | 0.0357 | 0.8214 | 2/2 | 11.35s | No |
| `sample_clear.jpg` | Clear printed | 1 | 0.0100 | 0.0714 | 0.7892 | 2/2 | 5.27s | No |
| `sample_clear.jpeg` | Clear printed | 1 | 0.0100 | 0.0714 | 0.7892 | 2/2 | 5.49s | No |
| `sample_blurred.png` | Blurred | 1 | 0.0500 | 0.2857 | 0.5668 | 2/2 | 6.88s | **Yes** |
| `sample_rotated.png` | Rotated +5° | 1 | **0.0000** | **0.0000** | 0.8460 | 2/2 | 8.67s | No |
| `sample_lowres.png` | Low-resolution | 1 | 0.0100 | 0.0714 | 0.7461 | 2/2 | 2.96s | **Yes** |
| `sample_cursive_font_synthetic.png` | Synthetic cursive font* | 1 | 0.0364 | 0.2222 | 0.8645 | 1/1 | 2.93s | No |
| `sample_digital.pdf` | Digital PDF | 2 | **0.0000** | **0.0000** | 1.0000 | 3/3 | **0.009s** | No |
| `sample_scanned_multipage.pdf` | Scanned PDF | 2 | 0.0067 | 0.0435 | 0.8681 | 3/3 | 13.33s | No |

**Aggregate (9 tested documents):**
- Mean CER: **`0.0142`** (`1.42%`)
- Mean WER: **`0.0890`** (`8.90%`)
- Text Extraction Success Rate: **`100.0%`** (9/9)
- Question Detection Success Rate: **`100.0%`** (9/9 — improved from `77.78%` after adding the line-start `01:`/`O1:` → `Q1:` normalization)
- Answer Segmentation Success Rate: **`100.0%`** (9/9)
- Average Time / Page (CPU): **`6.32s`**

> \* **Honest Handwriting Disclosure:** `sample_cursive_font_synthetic.png` uses a cursive computer font as a **synthetic proxy**, NOT real human handwriting. Performance on **real scanned handwritten student answer sheets is still PENDING** collection and manual ground-truth transcription.

---

## 15. Known Limitations

1. **Real Handwriting Pending:** EasyOCR handwriting recognition is experimental and heavily depends on penmanship, ruling lines, lighting, and scan resolution. Real handwritten answer sheets have not yet been benchmarked.
2. **CPU Speed:** Scanned image OCR takes ~`5–13s/page` on CPU (digital PDFs take `< 0.05s`).
3. **Punctuation Errors on Scans:** EasyOCR occasionally confuses `.` with `:` or `t`/`l` under blur (e.g., `to` → `t0`, `software` → `soltware` on heavily blurred scans).
4. **Complex Layouts:** Multi-column exam layouts, marginalia, crossed-out text, tables, and hand-drawn diagrams/equations require manual review.
5. **PyMuPDF Legacy Notice:** A harmless `FutureWarning` may appear if external test code imports `fitz`; production modules prefer `import pymupdf as fitz`.
6. **Standalone Only:** Per Phase 3 scope, the OCR engine is not yet integrated with the Phase 1/2 AI evaluation engine, backend, frontend, or database.
