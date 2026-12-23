-- ============================================================================
-- Phase 6 – Step 3: Normalized PostgreSQL Schema (Option A: 10 Tables, UUID PKs)
-- AI-Based Intelligent Answer Sheet Evaluation System (GradeLens)
-- Target: Supabase PostgreSQL 17+
--
-- Design guarantees:
--   - UUID primary keys via gen_random_uuid()
--   - Safe ON DELETE RESTRICT rules on historical exams, submissions, evaluations,
--     and results so approved marks and audit history cannot be wiped accidentally
--   - Strict CHECK constraints on marks, percentages, confidences, roles, statuses
--   - JSONB only for genuinely structured flexible payloads (rubrics, OCR JSON,
--     keywords, concepts, rubric breakdowns, audit history)
--   - Automatic updated_at triggers
--   - Idempotent (safe to re-run without destroying existing records)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Shared trigger function to maintain updated_at timestamps
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

-- ----------------------------------------------------------------------------
-- 1. users
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name       VARCHAR(120) NOT NULL,
    email           VARCHAR(255) NOT NULL,
    password_hash   VARCHAR(255) NOT NULL,
    role            VARCHAR(20)  NOT NULL,
    institution     VARCHAR(200) NOT NULL DEFAULT '',
    identifier      VARCHAR(64)  NOT NULL DEFAULT '',
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT ck_users_role CHECK (role IN ('teacher', 'student')),
    CONSTRAINT ck_users_full_name_len CHECK (char_length(trim(full_name)) >= 2)
);

CREATE INDEX IF NOT EXISTS ix_users_role ON public.users (role);
CREATE INDEX IF NOT EXISTS ix_users_is_active ON public.users (is_active);

DROP TRIGGER IF EXISTS trg_users_updated_at ON public.users;
CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON public.users
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 2. examinations
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.examinations (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    teacher_id          UUID          NOT NULL,
    code                VARCHAR(32)   NOT NULL DEFAULT 'CS101',
    title               VARCHAR(200)  NOT NULL,
    subject             VARCHAR(120)  NOT NULL,
    semester            VARCHAR(64)   NOT NULL DEFAULT 'Semester V',
    description         TEXT          NOT NULL DEFAULT '',
    examination_date    VARCHAR(32)   NOT NULL,
    due_date            VARCHAR(32)   NOT NULL DEFAULT '',
    duration            INTEGER       NOT NULL DEFAULT 60,
    total_marks         NUMERIC(8, 2) NOT NULL DEFAULT 0.00,
    number_of_questions INTEGER       NOT NULL DEFAULT 0,
    enrolled_students   INTEGER       NOT NULL DEFAULT 0,
    status              VARCHAR(32)   NOT NULL DEFAULT 'upcoming',
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_examinations_teacher
        FOREIGN KEY (teacher_id) REFERENCES public.users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_examinations_duration CHECK (duration > 0 AND duration <= 600),
    CONSTRAINT ck_examinations_total_marks CHECK (total_marks >= 0),
    CONSTRAINT ck_examinations_num_questions CHECK (number_of_questions >= 0),
    CONSTRAINT ck_examinations_enrolled CHECK (enrolled_students >= 0),
    CONSTRAINT ck_examinations_status
        CHECK (status IN ('draft', 'upcoming', 'active', 'completed', 'archived'))
);

CREATE INDEX IF NOT EXISTS ix_examinations_teacher_id ON public.examinations (teacher_id);
CREATE INDEX IF NOT EXISTS ix_examinations_subject ON public.examinations (subject);
CREATE INDEX IF NOT EXISTS ix_examinations_status ON public.examinations (status);

DROP TRIGGER IF EXISTS trg_examinations_updated_at ON public.examinations;
CREATE TRIGGER trg_examinations_updated_at
    BEFORE UPDATE ON public.examinations
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 3. questions
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.questions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    examination_id  UUID          NOT NULL,
    question_number VARCHAR(24)   NOT NULL,
    question_text   TEXT          NOT NULL,
    maximum_marks   NUMERIC(8, 2) NOT NULL,
    keywords        JSONB         NOT NULL DEFAULT '[]'::jsonb,
    concepts        JSONB         NOT NULL DEFAULT '[]'::jsonb,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_questions_examination
        FOREIGN KEY (examination_id) REFERENCES public.examinations (id) ON DELETE RESTRICT,
    CONSTRAINT uq_questions_exam_number UNIQUE (examination_id, question_number),
    CONSTRAINT ck_questions_max_marks CHECK (maximum_marks > 0 AND maximum_marks <= 200)
);

CREATE INDEX IF NOT EXISTS ix_questions_examination_id ON public.questions (examination_id);

DROP TRIGGER IF EXISTS trg_questions_updated_at ON public.questions;
CREATE TRIGGER trg_questions_updated_at
    BEFORE UPDATE ON public.questions
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 4. reference_answers
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.reference_answers (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    question_id      UUID        NOT NULL,
    reference_answer TEXT        NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_reference_answers_question
        FOREIGN KEY (question_id) REFERENCES public.questions (id) ON DELETE CASCADE,
    CONSTRAINT uq_reference_answers_question UNIQUE (question_id)
);

DROP TRIGGER IF EXISTS trg_reference_answers_updated_at ON public.reference_answers;
CREATE TRIGGER trg_reference_answers_updated_at
    BEFORE UPDATE ON public.reference_answers
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 5. rubrics
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.rubrics (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    question_id   UUID          NOT NULL,
    rubric_data   JSONB         NOT NULL DEFAULT '{}'::jsonb,
    maximum_marks NUMERIC(8, 2) NOT NULL,
    created_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_rubrics_question
        FOREIGN KEY (question_id) REFERENCES public.questions (id) ON DELETE CASCADE,
    CONSTRAINT uq_rubrics_question UNIQUE (question_id),
    CONSTRAINT ck_rubrics_max_marks CHECK (maximum_marks > 0 AND maximum_marks <= 200),
    CONSTRAINT ck_rubrics_json_object CHECK (jsonb_typeof(rubric_data) = 'object')
);

DROP TRIGGER IF EXISTS trg_rubrics_updated_at ON public.rubrics;
CREATE TRIGGER trg_rubrics_updated_at
    BEFORE UPDATE ON public.rubrics
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 6. answer_sheets
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.answer_sheets (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id         UUID         NOT NULL,
    examination_id     UUID         NOT NULL,
    storage_path       VARCHAR(512) NOT NULL,
    original_filename  VARCHAR(255) NOT NULL,
    stored_filename    VARCHAR(255) NOT NULL,
    file_type          VARCHAR(120) NOT NULL DEFAULT '',
    file_size          INTEGER      NOT NULL,
    upload_status      VARCHAR(48)  NOT NULL DEFAULT 'Uploaded',
    ocr_status         VARCHAR(48)  NOT NULL DEFAULT 'Uploaded',
    evaluation_status  VARCHAR(48)  NOT NULL DEFAULT 'Uploaded',
    ocr_confidence     NUMERIC(5, 4),
    ocr_raw_text       TEXT         NOT NULL DEFAULT '',
    ocr_cleaned_text   TEXT         NOT NULL DEFAULT '',
    ocr_extracted_json JSONB,
    error_message      TEXT         NOT NULL DEFAULT '',
    uploaded_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_answer_sheets_student
        FOREIGN KEY (student_id) REFERENCES public.users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_answer_sheets_examination
        FOREIGN KEY (examination_id) REFERENCES public.examinations (id) ON DELETE RESTRICT,
    CONSTRAINT uq_answer_sheets_stored_filename UNIQUE (stored_filename),
    CONSTRAINT ck_answer_sheets_file_size CHECK (file_size > 0),
    CONSTRAINT ck_answer_sheets_ocr_conf
        CHECK (ocr_confidence IS NULL OR (ocr_confidence >= 0 AND ocr_confidence <= 1))
);

CREATE INDEX IF NOT EXISTS ix_answer_sheets_student_id ON public.answer_sheets (student_id);
CREATE INDEX IF NOT EXISTS ix_answer_sheets_examination_id ON public.answer_sheets (examination_id);
CREATE INDEX IF NOT EXISTS ix_answer_sheets_evaluation_status ON public.answer_sheets (evaluation_status);

DROP TRIGGER IF EXISTS trg_answer_sheets_updated_at ON public.answer_sheets;
CREATE TRIGGER trg_answer_sheets_updated_at
    BEFORE UPDATE ON public.answer_sheets
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 7. extracted_answers
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.extracted_answers (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    answer_sheet_id   UUID        NOT NULL,
    question_id       UUID        NOT NULL,
    extracted_text    TEXT        NOT NULL DEFAULT '',
    page_number       INTEGER,
    confidence_score  NUMERIC(5, 4),
    extraction_status VARCHAR(48) NOT NULL DEFAULT 'extracted',
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_extracted_answers_sheet
        FOREIGN KEY (answer_sheet_id) REFERENCES public.answer_sheets (id) ON DELETE CASCADE,
    CONSTRAINT fk_extracted_answers_question
        FOREIGN KEY (question_id) REFERENCES public.questions (id) ON DELETE RESTRICT,
    CONSTRAINT uq_extracted_answers_sheet_question UNIQUE (answer_sheet_id, question_id),
    CONSTRAINT ck_extracted_answers_page CHECK (page_number IS NULL OR page_number >= 1),
    CONSTRAINT ck_extracted_answers_conf
        CHECK (confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1))
);

CREATE INDEX IF NOT EXISTS ix_extracted_answers_sheet_id ON public.extracted_answers (answer_sheet_id);
CREATE INDEX IF NOT EXISTS ix_extracted_answers_question_id ON public.extracted_answers (question_id);

-- ----------------------------------------------------------------------------
-- 8. evaluations
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.evaluations (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    answer_sheet_id        UUID          NOT NULL,
    question_id            UUID          NOT NULL,
    original_ai_marks      NUMERIC(8, 2) NOT NULL DEFAULT 0.00,
    awarded_marks          NUMERIC(8, 2) NOT NULL DEFAULT 0.00,
    maximum_marks          NUMERIC(8, 2) NOT NULL,
    similarity_score       NUMERIC(5, 4),
    keyword_coverage       NUMERIC(5, 4),
    concept_coverage       NUMERIC(5, 4),
    matched_keywords       JSONB         NOT NULL DEFAULT '[]'::jsonb,
    missing_keywords       JSONB         NOT NULL DEFAULT '[]'::jsonb,
    rubric_evaluation      JSONB         NOT NULL DEFAULT '{}'::jsonb,
    evaluation_confidence  NUMERIC(5, 4),
    requires_manual_review BOOLEAN       NOT NULL DEFAULT FALSE,
    feedback               TEXT          NOT NULL DEFAULT '',
    teacher_note           TEXT          NOT NULL DEFAULT '',
    evaluation_status      VARCHAR(48)   NOT NULL DEFAULT 'evaluated',
    evaluated_at           TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at             TIMESTAMPTZ   NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_evaluations_sheet
        FOREIGN KEY (answer_sheet_id) REFERENCES public.answer_sheets (id) ON DELETE RESTRICT,
    CONSTRAINT fk_evaluations_question
        FOREIGN KEY (question_id) REFERENCES public.questions (id) ON DELETE RESTRICT,
    CONSTRAINT uq_evaluations_sheet_question UNIQUE (answer_sheet_id, question_id),
    CONSTRAINT ck_evaluations_max_marks CHECK (maximum_marks > 0),
    CONSTRAINT ck_evaluations_original_ai_marks
        CHECK (original_ai_marks >= 0 AND original_ai_marks <= maximum_marks),
    CONSTRAINT ck_evaluations_awarded_marks
        CHECK (awarded_marks >= 0 AND awarded_marks <= maximum_marks),
    CONSTRAINT ck_evaluations_similarity
        CHECK (similarity_score IS NULL OR (similarity_score >= 0 AND similarity_score <= 1)),
    CONSTRAINT ck_evaluations_kw_cov
        CHECK (keyword_coverage IS NULL OR (keyword_coverage >= 0 AND keyword_coverage <= 1)),
    CONSTRAINT ck_evaluations_concept_cov
        CHECK (concept_coverage IS NULL OR (concept_coverage >= 0 AND concept_coverage <= 1)),
    CONSTRAINT ck_evaluations_confidence
        CHECK (evaluation_confidence IS NULL OR (evaluation_confidence >= 0 AND evaluation_confidence <= 1))
);

CREATE INDEX IF NOT EXISTS ix_evaluations_sheet_id ON public.evaluations (answer_sheet_id);
CREATE INDEX IF NOT EXISTS ix_evaluations_question_id ON public.evaluations (question_id);
CREATE INDEX IF NOT EXISTS ix_evaluations_status ON public.evaluations (evaluation_status);

DROP TRIGGER IF EXISTS trg_evaluations_updated_at ON public.evaluations;
CREATE TRIGGER trg_evaluations_updated_at
    BEFORE UPDATE ON public.evaluations
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 9. results
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.results (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    answer_sheet_id        UUID          NOT NULL,
    student_id             UUID          NOT NULL,
    examination_id         UUID          NOT NULL,
    total_marks            NUMERIC(8, 2) NOT NULL DEFAULT 0.00,
    maximum_marks          NUMERIC(8, 2) NOT NULL DEFAULT 0.00,
    percentage             NUMERIC(5, 2) NOT NULL DEFAULT 0.00,
    grade                  VARCHAR(8)    NOT NULL DEFAULT 'F',
    approval_status        VARCHAR(48)   NOT NULL DEFAULT 'pending',
    original_ai_marks      NUMERIC(8, 2) NOT NULL DEFAULT 0.00,
    final_marks            NUMERIC(8, 2) NOT NULL DEFAULT 0.00,
    evaluation_confidence  NUMERIC(5, 4),
    requires_manual_review BOOLEAN       NOT NULL DEFAULT FALSE,
    manual_review_reasons  JSONB         NOT NULL DEFAULT '[]'::jsonb,
    teacher_comment        TEXT          NOT NULL DEFAULT '',
    audit_history          JSONB         NOT NULL DEFAULT '[]'::jsonb,
    approved_by            UUID,
    approved_at            TIMESTAMPTZ,
    created_at             TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at             TIMESTAMPTZ   NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_results_sheet
        FOREIGN KEY (answer_sheet_id) REFERENCES public.answer_sheets (id) ON DELETE RESTRICT,
    CONSTRAINT fk_results_student
        FOREIGN KEY (student_id) REFERENCES public.users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_results_examination
        FOREIGN KEY (examination_id) REFERENCES public.examinations (id) ON DELETE RESTRICT,
    CONSTRAINT fk_results_approved_by
        FOREIGN KEY (approved_by) REFERENCES public.users (id) ON DELETE SET NULL,
    CONSTRAINT uq_results_answer_sheet UNIQUE (answer_sheet_id),
    CONSTRAINT ck_results_total_marks CHECK (total_marks >= 0),
    CONSTRAINT ck_results_max_marks CHECK (maximum_marks >= 0),
    CONSTRAINT ck_results_original_ai_marks CHECK (original_ai_marks >= 0),
    CONSTRAINT ck_results_final_marks CHECK (final_marks >= 0),
    CONSTRAINT ck_results_percentage CHECK (percentage >= 0 AND percentage <= 100),
    CONSTRAINT ck_results_approval_status
        CHECK (approval_status IN ('pending', 'approved', 'manual_review_required')),
    CONSTRAINT ck_results_confidence
        CHECK (evaluation_confidence IS NULL OR (evaluation_confidence >= 0 AND evaluation_confidence <= 1))
);

CREATE INDEX IF NOT EXISTS ix_results_student_id ON public.results (student_id);
CREATE INDEX IF NOT EXISTS ix_results_examination_id ON public.results (examination_id);
CREATE INDEX IF NOT EXISTS ix_results_approval_status ON public.results (approval_status);

DROP TRIGGER IF EXISTS trg_results_updated_at ON public.results;
CREATE TRIGGER trg_results_updated_at
    BEFORE UPDATE ON public.results
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- 10. feedback
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.feedback (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    result_id     UUID        NOT NULL,
    question_id   UUID,
    feedback_text TEXT        NOT NULL,
    feedback_type VARCHAR(32) NOT NULL DEFAULT 'ai',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_feedback_result
        FOREIGN KEY (result_id) REFERENCES public.results (id) ON DELETE RESTRICT,
    CONSTRAINT fk_feedback_question
        FOREIGN KEY (question_id) REFERENCES public.questions (id) ON DELETE SET NULL,
    CONSTRAINT ck_feedback_type
        CHECK (feedback_type IN ('ai', 'teacher', 'manual_review', 'system'))
);

CREATE INDEX IF NOT EXISTS ix_feedback_result_id ON public.feedback (result_id);
CREATE INDEX IF NOT EXISTS ix_feedback_question_id ON public.feedback (question_id);
