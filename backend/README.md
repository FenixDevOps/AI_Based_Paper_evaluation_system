# Backend API — AI-Based Intelligent Answer Sheet Evaluation System (Phase 5)

FastAPI backend connecting the existing **Phase 4 React Frontend**, **Phase 3 OCR System**, and **Phase 1 AI Evaluation Engine** through clean adapter and service layers, with SQLAlchemy ORM persistence (SQLite local default, PostgreSQL-compatible) and JWT role-based authentication.

> **Preservation Guarantee:** Phase 1 (`evaluation/`), Phase 2 (`run_phase2.py`, `datasets/`, `PHASE2_REPORT.md`), and Phase 3 (`ocr/`, `ocr_main.py`, `README_OCR.md`) are reused strictly via adapters without modifying their core logic.

---

## 1. Architecture

```text
React Frontend (Phase 4)
        │  Axios + Bearer JWT
        ▼
FastAPI Routes (backend/routes/)
        │
        ▼
Service Layer (backend/services/) ──► SQLAlchemy ORM (SQLite / PostgreSQL)
        │
        ├──► backend/adapters/ocr_adapter.py ──────► Phase 3: ocr.ocr_engine.run_ocr_pipeline
        │
        └──► backend/adapters/ai_engine_adapter.py ► Phase 1: evaluation.evaluation_engine.evaluate_answer
```

### Folder Structure

```text
backend/
├── main.py              # FastAPI app, lifespan init_db(), CORS, /health
├── config.py            # Pydantic Settings (.env driven)
├── database.py          # SQLAlchemy engine, SessionLocal, FK pragma
├── requirements.txt     # Backend dependencies
├── .env.example         # Environment variable template (no real secrets)
├── adapters/
│   ├── ocr_adapter.py       # Thin wrapper over Phase 3 OCR engine
│   └── ai_engine_adapter.py # Thin wrapper over Phase 1 AI evaluation engine
├── models/              # ORM tables: User, Examination, Question, Submission, Result
├── schemas/             # Pydantic request/response contracts
├── routes/              # auth, exams, questions, uploads, evaluation, results
├── services/            # Business logic and transaction handling
├── utils/               # bcrypt/JWT security, rubric validators, safe file uploads
├── uploads/             # Controlled document storage (git-ignored)
└── tests/               # Pytest + HTTPX suite (11 tests, incl. real OCR + AI E2E)
```

---

## 2. Prerequisites & Setup

- **Python:** 3.11 or 3.12
- **Virtual environment (recommended from project root):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r backend/requirements.txt
```

### Environment Variables

Copy `backend/.env.example` to `backend/.env` and customize values (never commit `backend/.env`):

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | `AI Answer Sheet Evaluation System` | FastAPI title & `/health` name |
| `APP_ENV` | `development` | Set to `production` to enforce explicit JWT secret |
| `DATABASE_URL` | `sqlite:///.../backend/gradelens.db` | SQLite default; supports `postgresql://...` |
| `JWT_SECRET_KEY` | *(ephemeral dev key if unset)* | Required in production (`openssl rand -hex 32`) |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `720` | Token validity window |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated allowed origins |
| `UPLOAD_DIR` | `./uploads` | Controlled directory for answer sheets |
| `MAX_UPLOAD_SIZE_MB` | `15` | Upload size cap |
| `AI_MODEL_NAME` | `sentence-transformers/all-MiniLM-L6-v2` | Phase 1 embedding model |
| `OCR_LANGUAGES` | `en` | Phase 3 EasyOCR languages |
| `OCR_PDF_DPI` | `200` | PDF render DPI for scanned pages |

---

## 3. Running the Backend

Run from the **project root** (`AI based paper evaluation system`):

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

- Health check: `http://127.0.0.1:8000/health`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

### Connecting the Frontend

Copy `frontend/.env.example` to `frontend/.env` if overriding the default API URL:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

Then start the frontend in a second terminal:

```powershell
Set-Location frontend
npm run dev
```

---

## 4. API Endpoints

| Method | Path | Auth / Role | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Backend health check |
| `POST` | `/register` | Public | Register `teacher` or `student` (bcrypt + JWT) |
| `POST` | `/login` | Public | Authenticate & receive JWT access token |
| `GET` | `/me` | Authenticated | Current user profile (no password hash) |
| `PUT` | `/profile` | Authenticated | Update name, email, or institution |
| `POST` | `/exams` | Teacher | Create examination |
| `GET` | `/exams` | Authenticated | List exams (teacher-owned or student-available) |
| `GET` | `/exams/{exam_id}` | Authenticated | Retrieve examination details & questions |
| `PUT` | `/exams/{exam_id}` | Teacher (owner) | Update examination |
| `DELETE` | `/exams/{exam_id}` | Teacher (owner) | Delete examination |
| `POST` | `/questions` | Teacher (owner) | Add question with rubric validation |
| `GET` | `/questions/{exam_id}` | Authenticated | List questions for an exam |
| `PUT` | `/questions/{question_id}` | Teacher (owner) | Update question & recalculate exam total |
| `DELETE` | `/questions/{question_id}` | Teacher (owner) | Delete question & recalculate exam total |
| `POST` | `/upload` | Student | Upload validated PDF/JPG/JPEG/PNG answer sheet |
| `GET` | `/submissions` | Authenticated | List submissions scoped by role |
| `GET` | `/submissions/{submission_id}` | Owner / Teacher | Retrieve single submission status |
| `POST` | `/evaluate` | Owner / Teacher | Run Phase 3 OCR + Phase 1 AI evaluation |
| `GET` | `/results` | Authenticated | List results scoped by role |
| `GET` | `/results/{result_id}` | Owner / Teacher | Retrieve question-wise result |
| `PUT` | `/results/{result_id}` | Teacher (owner) | Modify marks, add comments, approve (keeps `original_ai_marks` + `audit_history`) |
| `GET` | `/analytics/summary` | Teacher | Live aggregated analytics for charts |

---

## 5. Authentication & Security

- Passwords are hashed directly with `bcrypt` (never stored or returned in plain text).
- Access tokens are signed JWTs (`PyJWT`) passed via `Authorization: Bearer <token>`.
- Role-based guards (`require_teacher`, `require_student`) enforce strict ownership and prevent students from modifying marks (`HTTP 403`).
- Uploads verify file extensions, magic bytes, file size limits, and generate UUID filenames inside `UPLOAD_DIR` to defend against path traversal.
- CORS uses explicit origins from `CORS_ORIGINS` (never `*` with credentials).

---

## 6. Database Notes (SQLite & PostgreSQL)

- Default development database: `backend/gradelens.db` (auto-initialized on startup, SQLite `PRAGMA foreign_keys=ON` enabled).
- To switch to PostgreSQL, install `psycopg2-binary` (or `psycopg`) and set `DATABASE_URL=postgresql://user:pass@host:5432/dbname` in `.env`. Tables and relationships remain compatible without code changes.
- Uploaded files are stored on disk under `UPLOAD_DIR`; only metadata and storage paths are stored in the database.

---

## 7. Existing OCR & AI Engine Integration

- **OCR (`backend/adapters/ocr_adapter.py`):** Caches a singleton `AnswerSheetOCR` instance and invokes `ocr.ocr_engine.run_ocr_pipeline(...)`. Digital PDFs extract embedded text via PyMuPDF; scanned PDFs and images run through EasyOCR + preprocessing. Low-confidence or ambiguous extractions flag `Manual review required`.
- **AI Engine (`backend/adapters/ai_engine_adapter.py`):** Caches a singleton `SemanticSimilarityEngine` (`all-MiniLM-L6-v2`) and invokes `evaluation.evaluation_engine.evaluate_answer(...)`. Awarded marks are strictly clamped to `[0, max_marks]`; failures raise explicit errors rather than producing fabricated scores.

---

## 8. Testing

Run the isolated backend test suite (temp SQLite DB + temp upload dir + real Phase 3 OCR + real Phase 1 AI evaluation):

```powershell
python -m pytest backend/tests -v
```

Latest verified run: **11 passed in 16.29s** (2 upstream Starlette deprecation warnings).

---

## 9. Troubleshooting

- **`JWT_SECRET_KEY must be configured...`:** Occurs when `APP_ENV=production` without a valid secret in `.env`. Generate one with `python -c "import secrets; print(secrets.token_hex(32))"`.
- **Frontend shows `API Offline`:** Ensure Uvicorn is running on `http://127.0.0.1:8000` and `CORS_ORIGINS` includes your frontend URL (e.g., `http://localhost:5173`).
- **Slow first `/evaluate` request:** First invocation loads `all-MiniLM-L6-v2` (and EasyOCR reader for scanned PDFs/images) into memory; subsequent requests reuse the cached singletons.
- **Database locked / reset during local dev:** Stop Uvicorn and delete `backend/gradelens.db`; restarting recreates clean tables.
