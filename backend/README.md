# Backend API & Database — AI-Based Intelligent Answer Sheet Evaluation System (Phases 5 & 6)

FastAPI backend connecting the existing **Phase 4 React Frontend**, **Phase 3 OCR System**, and **Phase 1 AI Evaluation Engine** to a **Supabase PostgreSQL 17** cloud database (10-table normalized UUID schema via SQLAlchemy 2.0 + `psycopg`), **Alembic** migrations, **Row Level Security (RLS)** aligned with custom FastAPI JWT authentication, and **private Supabase Storage** (`answer-sheets` bucket).

> **Preservation Guarantee:** Phase 1 (`evaluation/`), Phase 2 (`run_phase2.py`, `datasets/`, `PHASE2_REPORT.md`), and Phase 3 (`ocr/`, `ocr_main.py`, `README_OCR.md`) remain unmodified and are reused strictly through `backend/adapters/`. Legacy Phase 5 SQLite models remain on disk untouched for reference; active backend runtime and tests use `backend/models/pg_models.py` (`PgBase`).

---

## 1. Architecture Overview

```text
React Frontend (Phase 4)
        │  Axios + Bearer JWT (UUID IDs)
        ▼
FastAPI Routes (backend/routes/)
        │
        ▼
Service Layer (backend/services/)
        ├──► SQLAlchemy 2.0 + psycopg (backend/database.py)
        │       └──► Supabase PostgreSQL 17 (10 normalized UUID tables + RLS)
        │       └──► Isolated SQLite fallback (unit tests / offline dev)
        │
        ├──► Supabase Storage (backend/services/storage_service.py)
        │       └──► Private bucket: answer-sheets (signed URLs + OCR temp copy)
        │
        ├──► backend/adapters/ocr_adapter.py ───────► Phase 3: ocr.ocr_engine.run_ocr_pipeline
        │
        └──► backend/adapters/ai_engine_adapter.py ─► Phase 1: evaluation.evaluation_engine.evaluate_answer
```

### Folder Structure

```text
backend/
├── main.py                      # FastAPI app, lifespan init_db(), CORS, live DB /health
├── config.py                    # Pydantic Settings (.env driven, pool tuning, Supabase keys)
├── database.py                  # Shared engine, QueuePool, transactional_session(), health check
├── requirements.txt             # FastAPI, SQLAlchemy, psycopg, alembic, supabase, bcrypt, PyJWT
├── .env.example                 # Safe empty-placeholder environment template
├── alembic.ini                  # Alembic configuration (reads URL dynamically in env.py)
├── alembic/
│   ├── env.py                   # Uses create_engine directly (safe for URL-encoded '%' passwords)
│   ├── script.py.mako
│   └── versions/
│       └── 0001_initial_uuid_schema.py
├── sql/
│   ├── 001_schema.sql           # Idempotent 10-table UUID PostgreSQL DDL, CHECKs, triggers
│   └── 002_rls_policies.sql     # PostgREST lockdown + custom-JWT RLS helpers + 20 policies
├── scripts/
│   └── migrate_sqlite_to_postgres.py  # Backup-first, deterministic UUIDv5 SQLite -> PG migrator
├── adapters/
│   ├── ocr_adapter.py           # Thin wrapper over Phase 3 OCR engine
│   └── ai_engine_adapter.py     # Thin wrapper over Phase 1 AI evaluation engine
├── models/
│   ├── pg_models.py             # Active 10-table normalized UUID ORM graph (PgBase)
│   └── user.py, exam.py, ...    # Preserved legacy Phase 5 integer-PK models
├── schemas/                     # UUID Pydantic request/response contracts
├── routes/                      # auth, exams, questions, uploads, evaluation, results
├── services/                    # Business logic + storage_service.py (private Supabase bucket)
├── utils/                       # security.py (bcrypt/JWT), rls.py, validators.py, file_handler.py
├── uploads/                     # Local fallback storage for isolated tests (git-ignored)
└── tests/                       # 15-test Pytest + HTTPX suite (PgBase + real OCR + AI E2E)
```

---

## 2. Prerequisites & Supabase Project Setup

- **Python:** 3.11 or 3.12
- **Free-tier Supabase project:** https://supabase.com/

1. Create a free Supabase account and project (choose the nearest region and save your database password securely).
2. In **Project Settings → API Keys**, copy:
   - **Project URL** → `SUPABASE_URL`
   - **Publishable / `anon` key** → `SUPABASE_ANON_KEY`
   - **Secret / `service_role` key** → `SUPABASE_SERVICE_ROLE_KEY` (**backend only — NEVER put in `frontend/.env` or commit to Git**)
3. Click **Connect** at the top of the Supabase dashboard and select **Session pooler** (IPv4-friendly, port `5432`, type `URI`).
4. Modify the copied URI:
   - Change `postgresql://` to `postgresql+psycopg://`
   - Replace `[YOUR-DATABASE-PASSWORD]` with your **URL-encoded** database password (e.g., `@` → `%40`, `#` → `%23`, `/` → `%2F`, `:` → `%3A`)
   - Append `?sslmode=require`

### Install Dependencies

From the **project root** (`AI based paper evaluation system`):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r backend/requirements.txt
```

---

## 3. Environment Configuration

Copy [backend/.env.example](.env.example) to `backend/.env` (**git-ignored** — never commit real credentials):

```powershell
Copy-Item backend\.env.example backend\.env
python -c "import secrets; print(secrets.token_hex(32))"
```

| Variable | Default / Format | Purpose |
|---|---|---|
| `APP_NAME` | `AI Answer Sheet Evaluation System` | FastAPI title and `/health` name |
| `APP_ENV` | `development` | Set `production` to enforce explicit `JWT_SECRET_KEY` |
| `DEBUG` | `true` | Verbose logging in development |
| `SUPABASE_URL` | *(empty in `.env.example`)* | Supabase project URL |
| `SUPABASE_ANON_KEY` | *(empty in `.env.example`)* | Public/publishable key (never used to bypass backend auth) |
| `SUPABASE_SERVICE_ROLE_KEY` | *(empty in `.env.example`)* | Backend-only secret key for private Storage |
| `SUPABASE_STORAGE_BUCKET` | `answer-sheets` | Private bucket for student answer sheets |
| `DATABASE_URL` | `postgresql+psycopg://...sslmode=require` | Supabase PostgreSQL URI (SQLite fallback if unset) |
| `JWT_SECRET_KEY` | *(64-char random hex)* | HS256 signing key (required in production) |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `720` | Token validity (12 hours) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Explicit allowed origins (never `*` with credentials) |
| `UPLOAD_DIR` | `./uploads` | Local fallback upload directory (isolated tests) |
| `MAX_UPLOAD_SIZE_MB` | `15` | Upload size limit |
| `AI_MODEL_NAME` | `sentence-transformers/all-MiniLM-L6-v2` | Phase 1 embedding model |
| `OCR_LANGUAGES` | `en` | Phase 3 EasyOCR language list |
| `OCR_PDF_DPI` | `200` | Render DPI for scanned PDF pages |

---

## 4. Database Schema (10 Normalized UUID Tables)

Defined identically in [backend/sql/001_schema.sql](sql/001_schema.sql) and [backend/models/pg_models.py](models/pg_models.py). All primary keys are `UUID` (`gen_random_uuid()`), timestamps are `TIMESTAMPTZ`, marks/scores use `NUMERIC`, and `JSONB` is reserved strictly for structured flexible payloads.

| # | Table | Key Columns & Purpose | Key Constraints |
|---|---|---|---|
| 1 | `users` | `id`, `full_name`, `email`, `password_hash`, `role`, `institution`, `identifier`, `is_active`, timestamps | `UNIQUE(email)`, `CHECK(role IN ('teacher','student'))`, `CHECK(length(trim(full_name)) >= 2)` |
| 2 | `examinations` | `id`, `teacher_id`, `code`, `title`, `subject`, `semester`, `description`, `examination_date`, `due_date`, `duration`, `total_marks`, `number_of_questions`, `enrolled_students`, `status`, timestamps | `CHECK(duration 1..600)`, `CHECK(status IN ('draft','upcoming','active','completed','archived'))` |
| 3 | `questions` | `id`, `examination_id`, `question_number`, `question_text`, `maximum_marks`, `keywords` (`JSONB`), `concepts` (`JSONB`), timestamps | `UNIQUE(examination_id, question_number)`, `CHECK(maximum_marks > 0 AND <= 200)` |
| 4 | `reference_answers` | `id`, `question_id`, `reference_answer`, timestamps | `UNIQUE(question_id)` (1:1 with `questions`) |
| 5 | `rubrics` | `id`, `question_id`, `rubric_data` (`JSONB`), `maximum_marks`, timestamps | `UNIQUE(question_id)`, `jsonb_typeof(rubric_data) = 'object'`, `CHECK(maximum_marks > 0 AND <= 200)` |
| 6 | `answer_sheets` | `id`, `student_id`, `examination_id`, `storage_path`, `original_filename`, `stored_filename`, `file_type`, `file_size`, `upload_status`, `ocr_status`, `evaluation_status`, `ocr_confidence`, `ocr_raw_text`, `ocr_cleaned_text`, `ocr_extracted_json` (`JSONB`), `error_message`, timestamps | `UNIQUE(stored_filename)`, `CHECK(file_size > 0)`, `CHECK(ocr_confidence 0..1)` |
| 7 | `extracted_answers` | `id`, `answer_sheet_id`, `question_id`, `extracted_text`, `page_number`, `confidence_score`, `extraction_status`, `created_at` | `UNIQUE(answer_sheet_id, question_id)`, `CHECK(page_number >= 1)`, `CHECK(confidence_score 0..1)` |
| 8 | `evaluations` | `id`, `answer_sheet_id`, `question_id`, `original_ai_marks`, `awarded_marks`, `maximum_marks`, `similarity_score`, `keyword_coverage`, `concept_coverage`, `matched_keywords`/`missing_keywords`/`rubric_evaluation` (`JSONB`), `evaluation_confidence`, `requires_manual_review`, `feedback`, `teacher_note`, `evaluation_status`, timestamps | `UNIQUE(answer_sheet_id, question_id)`, `CHECK(0 <= marks <= maximum_marks)`, scores `0..1` |
| 9 | `results` | `id`, `answer_sheet_id`, `student_id`, `examination_id`, `total_marks`, `maximum_marks`, `original_ai_marks`, `final_marks`, `percentage`, `grade`, `approval_status`, `evaluation_confidence`, `requires_manual_review`, `manual_review_reasons`/`audit_history` (`JSONB`), `teacher_comment`, `approved_by`, `approved_at`, timestamps | `UNIQUE(answer_sheet_id)` (1:1 final result), `CHECK(percentage 0..100)`, valid `approval_status` |
| 10 | `feedback` | `id`, `result_id`, `question_id` (nullable), `feedback_text`, `feedback_type`, `created_at` | `CHECK(feedback_type IN ('ai','teacher','manual_review','system'))` |

Shared trigger function `public.set_updated_at()` automatically updates `updated_at` on the 8 tables that track updates.

---

## 5. Table Relationships & Deletion Safety (16 Foreign Keys)

Historical academic records use **`ON DELETE RESTRICT`** so deleting a parent cannot silently wipe exams, submissions, evaluations, approved marks, or audit trails:

- **`ON DELETE RESTRICT` (protected history):**
  - `examinations.teacher_id → users.id`
  - `questions.examination_id → examinations.id`
  - `answer_sheets.student_id → users.id`
  - `answer_sheets.examination_id → examinations.id`
  - `extracted_answers.question_id → questions.id`
  - `evaluations.answer_sheet_id → answer_sheets.id`
  - `evaluations.question_id → questions.id`
  - `results.answer_sheet_id → answer_sheets.id`
  - `results.student_id → users.id`
  - `results.examination_id → examinations.id`
  - `feedback.result_id → results.id`
- **`ON DELETE CASCADE` (pure dependents only):**
  - `reference_answers.question_id → questions.id`
  - `rubrics.question_id → questions.id`
  - `extracted_answers.answer_sheet_id → answer_sheets.id`
- **`ON DELETE SET NULL` (optional audit/question links):**
  - `results.approved_by → users.id`
  - `feedback.question_id → questions.id`

API deletes hitting `RESTRICT` return **`HTTP 409 Conflict`** with a clear message recommending archiving instead.

---

## 6. SQLAlchemy Integration & Connection Pooling

Configured in [backend/database.py](database.py):

- **Pooling (PostgreSQL):** `QueuePool` (`pool_size=5`, `max_overflow=5`, `pool_timeout=30s`, `pool_recycle=1800s`, `pool_pre_ping=True`, `connect_timeout=10s`, SSL `sslmode=require`).
- **Session management:**
  - `get_db()` automatically calls `db.rollback()` on any unhandled exception before closing the session.
  - `transactional_session()` provides atomic commit/rollback for multi-table operations.
- **Dialect-aware startup (`init_db()`):**
  - On **PostgreSQL**: verifies live connectivity (`SELECT 1`) and checks that all 10 schema tables exist (**never** runs `create_all()` against Supabase).
  - On **SQLite**: creates the exact same 10-table `PgBase` schema for isolated local tests.
- **Live health check:** `GET /health` executes `SELECT 1` (and `SELECT version()` on PostgreSQL), returning `200 healthy` or `503 degraded` without leaking credentials.

---

## 7. Migrations (Alembic & SQLite → PostgreSQL)

### Alembic (Schema Versioning)

Baseline revision: `0001_initial_uuid_schema` ([backend/alembic/versions/0001_initial_uuid_schema.py](alembic/versions/0001_initial_uuid_schema.py)).

Run from the **project root**:

```powershell
# Check current revision
python -m alembic -c backend/alembic.ini current

# Apply migrations to a fresh empty PostgreSQL database
python -m alembic -c backend/alembic.ini upgrade head

# Stamp an already-provisioned database created via sql/001_schema.sql
python -m alembic -c backend/alembic.ini stamp head
```

### Migrating Legacy SQLite Data

[backend/scripts/migrate_sqlite_to_postgres.py](scripts/migrate_sqlite_to_postgres.py) performs a **backup-first, repeatable** migration from `backend/gradelens.db` (Integer PKs) into Supabase PostgreSQL (UUID PKs):

```powershell
python -m backend.scripts.migrate_sqlite_to_postgres
```

- Automatically backs up `backend/gradelens.db` to `backend/backups/` (git-ignored) before reading.
- Uses deterministic `UUIDv5` mapping so re-running never creates duplicate rows.
- Never deletes the source SQLite database or overwrites existing PostgreSQL accounts.
- Prints source counts, inserted/skipped stats, and live PostgreSQL table counts.

---

## 8. Security & Row Level Security (RLS)

Defined in [backend/sql/002_rls_policies.sql](sql/002_rls_policies.sql) and [backend/utils/rls.py](utils/rls.py).

> **Important Auth Architecture Note:** This system uses **custom FastAPI JWT authentication** (`bcrypt` + `PyJWT`), **not** Supabase Auth. Therefore PostgreSQL `auth.uid()` is always `NULL` and is **not** used in any policy.

Defense-in-depth layers:
1. **Public PostgREST Lockdown (default-deny):** `REVOKE ALL` on all tables, sequences, and functions in `public` from `anon` and `authenticated` (including `ALTER DEFAULT PRIVILEGES`). Even a leaked anon key cannot query database tables directly.
2. **RLS Enabled Everywhere:** `ENABLE ROW LEVEL SECURITY` on all 10 application tables (plus Supabase-enabled `alembic_version`).
3. **Custom Identity Helpers:** `app_current_user_id()` and `app_current_user_role()` read transaction-local `app.current_user_id` and `app.current_user_role` settings (via `set_rls_context()`).
4. **Least-Privilege Role (`gradelens_app`):** `NOLOGIN NOBYPASSRLS NOSUPERUSER` role governed by **20 scoped policies**:
   - `users`: self `SELECT` / `UPDATE` only.
   - `examinations` & `questions`: owning teacher CRUD; students `SELECT` published exams only (`upcoming`, `active`, `completed`).
   - `reference_answers` & `rubrics`: **owning teacher only** (zero student access — also stripped from student API responses in `exam_service.py`).
   - `answer_sheets`: student reads/inserts own; owning teacher reads/updates sheets for own exams.
   - `extracted_answers`, `evaluations`, `results`, `feedback`: student reads own only (**cannot** modify marks); owning teacher reads/writes for own exams.
5. **Backend Connection Caveat:** FastAPI connects as the `postgres` owner role (which bypasses RLS by design), so **FastAPI RBAC guards** (`require_teacher`, `require_student`, ownership checks) enforce authorization on live API requests unless a transaction explicitly executes `SET LOCAL ROLE gradelens_app` + `set_rls_context(...)`.

---

## 9. Supabase Storage Integration

Implemented in [backend/services/storage_service.py](services/storage_service.py):

- **Private bucket:** `answer-sheets` (`public=False`, `15 MB` cap, allowed MIME types: `application/pdf`, `image/jpeg`, `image/png`).
- **Safe paths:** `exams/{exam_uuid}/students/{student_uuid}/{file_uuid}.{ext}` (prevents traversal and overwrites).
- **Validation:** Reuses `backend/utils/file_handler.py` checks (extension allow-list, magic-byte inspection, non-empty, max size).
- **Storage-to-DB integrity:** Only metadata and `storage_path` are stored in PostgreSQL; binary files live in private Supabase Storage. If the DB commit fails, the uploaded cloud object is deleted automatically.
- **Temporary OCR processing:** `local_temp_copy_for_ocr(storage_path)` downloads the file to a temp file for the unchanged Phase 3 OCR engine and removes the temp file on exit.
- **Authorized access:** `GET /submissions/{submission_id}/download-url` issues short-lived signed URLs (`30–3600s`, default `300s`) strictly to the owning student or owning teacher.
- **Isolation:** When running SQLite unit tests (`is_postgres == False`), uploads transparently fall back to a temporary local directory.

---

## 10. Running & API Endpoints

Run from the **project root** (`AI based paper evaluation system`):

```powershell
# Terminal 1 — FastAPI Backend
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — React Frontend
Set-Location frontend
npm run dev
```

- Health check: `http://127.0.0.1:8000/health`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

| Method | Path | Auth / Role | Description |
|---|---|---|---|
| `GET` | `/health` | Public | API + live DB connectivity check (`SELECT 1`) |
| `POST` | `/register` | Public | Register `teacher` or `student` (UUID + bcrypt + JWT) |
| `POST` | `/login` | Public | Authenticate & issue HS256 JWT token |
| `GET` | `/me` | Authenticated | Current active user profile (no password hash) |
| `PUT` | `/profile` | Authenticated | Update name, email, or institution |
| `POST` | `/exams` | Teacher | Create examination |
| `GET` | `/exams` | Authenticated | List exams (hides reference answers/rubrics from students) |
| `GET` | `/exams/{exam_id}` | Authenticated | Exam details (solutions shown only to owning teacher) |
| `PUT` | `/exams/{exam_id}` | Teacher (owner) | Update examination |
| `DELETE` | `/exams/{exam_id}` | Teacher (owner) | Delete empty exam (`409` if history exists) |
| `POST` | `/questions` | Teacher (owner) | Add question + reference answer + rubric atomically |
| `GET` | `/questions/{exam_id}` | Authenticated | List exam questions (solutions owner-only) |
| `PUT` | `/questions/{question_id}` | Teacher (owner) | Update question, reference answer, rubric & exam total |
| `DELETE` | `/questions/{question_id}` | Teacher (owner) | Delete unreferenced question (`409` if evaluated) |
| `POST` | `/upload` | Student | Upload PDF/JPG/JPEG/PNG to private Supabase Storage |
| `GET` | `/submissions` | Authenticated | Role-scoped list of answer sheets |
| `GET` | `/submissions/{submission_id}` | Owner / Teacher | Retrieve single submission status |
| `GET` | `/submissions/{submission_id}/download-url` | Owner / Teacher | Short-lived signed URL for private cloud file |
| `POST` | `/evaluate` | Owner / Teacher | Run Phase 3 OCR + Phase 1 AI evaluation (persists normalized rows) |
| `GET` | `/results` | Authenticated | Role-scoped evaluation results |
| `GET` | `/results/{result_id}` | Owner / Teacher | Full question-wise result, feedback & audit history |
| `PUT` | `/results/{result_id}` | Teacher (owner) | Modify marks, add feedback, approve (preserves `original_ai_marks`) |
| `GET` | `/analytics/summary` | Teacher | Live aggregated analytics from PostgreSQL |

---

## 11. Testing Instructions

```powershell
# Isolated backend suite (15 tests: auth, expired JWT, DB constraints, rollback, real OCR + AI)
python -m pytest backend/tests -v

# Frontend production build check
Set-Location frontend
npm run build
```

Verified Phase 6 Step 10 results:
- **Backend Pytest:** `15 passed, 0 failed` (`17.28s`, 2 upstream Starlette deprecation warnings).
- **Frontend Build:** `vite build` succeeded (`2.88s`, 0 errors, 0 chunk-size warnings).
- **Live Supabase Checks (Steps 5–9):** PG 17 connectivity & rollback, Alembic `0001_initial_uuid_schema (head)`, SQLite `users` migration (`1 → 1`), RLS (`11/11` tables, `20` policies, `anon` blocked, cross-user isolation under `gradelens_app`), private Storage `answer-sheets` + signed URL (`HTTP 200`), and full-stack 12/12 E2E workflow.

---

## 12. Troubleshooting

- **`ModuleNotFoundError: No module named 'backend'`:** Start Uvicorn and Alembic from the **project root** (`AI based paper evaluation system`), not from inside `backend/`.
- **`password authentication failed for user "postgres"`:**
  - Verify your database password is **URL-encoded** in `DATABASE_URL` (`@` → `%40`, `#` → `%23`, etc.).
  - Never pass `%%`-escaped URLs directly to `create_engine()` (already handled in `backend/alembic/env.py`).
- **Network/IPv6 connection failure to Supabase:** Use the **Session pooler** URI (port `5432`, IPv4-compatible) from Supabase **Connect**, and keep `?sslmode=require`.
- **Frontend shows `API Offline`:** Ensure Uvicorn is running on `http://127.0.0.1:8000` and `CORS_ORIGINS` includes your frontend URL (e.g., `http://localhost:5173`).
- **`HTTP 409 Conflict` when deleting an exam or question:** Intentional `ON DELETE RESTRICT` protection preventing loss of student submissions, evaluations, or approved marks. Change exam status to `archived` instead.
- **Slow first `/evaluate` request:** First call loads `all-MiniLM-L6-v2` (and EasyOCR reader for scanned PDFs/images) into memory; subsequent calls reuse cached singletons.
- **Accidental secret paste into `.env.example`:** Always place real credentials strictly in git-ignored `backend/.env`. Rotate keys in Supabase Dashboard (and regenerate `JWT_SECRET_KEY`) if a secret is ever shared or exposed.
