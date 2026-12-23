-- ============================================================================
-- Phase 6 – Step 7: Security, Privilege Lockdown & Row Level Security (RLS)
-- AI-Based Intelligent Answer Sheet Evaluation System (GradeLens)
--
-- IMPORTANT AUTHENTICATION NOTE:
--   This project uses custom FastAPI JWT authentication (bcrypt + PyJWT),
--   NOT Supabase Auth. Therefore PostgreSQL `auth.uid()` is NULL and is NOT
--   used in these policies.
--
-- Defense-in-depth architecture:
--   1. Revoke ALL public PostgREST access from `anon` and `authenticated` roles
--      so stolen/public anon keys can NEVER read users, password hashes,
--      reference answers, answer sheets, or results directly.
--   2. Enable Row Level Security on ALL 10 tables (default-deny).
--   3. Provide transaction-scoped identity helpers reading:
--        current_setting('app.current_user_id', true)
--        current_setting('app.current_user_role', true)
--   4. Create least-privilege role `gradelens_app` (NOBYPASSRLS) with scoped
--      RLS policies for teachers and students.
--   5. Note: Connections as `postgres` (table owner) or `service_role` bypass
--      RLS — keep those strictly on the FastAPI backend alongside backend RBAC.
-- ============================================================================

-- 1. Lock down Supabase PostgREST public roles (default-deny)
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon, authenticated;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    REVOKE ALL ON TABLES FROM anon, authenticated;

-- 2. Transaction-scoped identity helpers (safe NULL when unset)
CREATE OR REPLACE FUNCTION public.app_current_user_id()
RETURNS UUID
LANGUAGE sql
STABLE
AS $$
    SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid;
$$;

CREATE OR REPLACE FUNCTION public.app_current_user_role()
RETURNS TEXT
LANGUAGE sql
STABLE
AS $$
    SELECT NULLIF(current_setting('app.current_user_role', true), '');
$$;

-- 3. Create non-superuser, NOBYPASSRLS application role for policy-enforced access
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gradelens_app') THEN
        CREATE ROLE gradelens_app NOLOGIN NOBYPASSRLS NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;
END;
$$;

GRANT USAGE ON SCHEMA public TO gradelens_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO gradelens_app;
GRANT EXECUTE ON FUNCTION public.app_current_user_id() TO gradelens_app;
GRANT EXECUTE ON FUNCTION public.app_current_user_role() TO gradelens_app;
GRANT gradelens_app TO CURRENT_USER;

-- 4. Enable Row Level Security on ALL 10 tables
ALTER TABLE public.users             ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.examinations      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.questions         ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reference_answers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.rubrics           ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.answer_sheets     ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.extracted_answers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evaluations       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.results           ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.feedback          ENABLE ROW LEVEL SECURITY;

-- 5. Policies: users
DROP POLICY IF EXISTS users_self_select ON public.users;
CREATE POLICY users_self_select ON public.users
    FOR SELECT TO gradelens_app
    USING (id = public.app_current_user_id());

DROP POLICY IF EXISTS users_self_update ON public.users;
CREATE POLICY users_self_update ON public.users
    FOR UPDATE TO gradelens_app
    USING (id = public.app_current_user_id())
    WITH CHECK (id = public.app_current_user_id());

-- 6. Policies: examinations
DROP POLICY IF EXISTS exams_teacher_all ON public.examinations;
CREATE POLICY exams_teacher_all ON public.examinations
    FOR ALL TO gradelens_app
    USING (
        public.app_current_user_role() = 'teacher'
        AND teacher_id = public.app_current_user_id()
    )
    WITH CHECK (
        public.app_current_user_role() = 'teacher'
        AND teacher_id = public.app_current_user_id()
    );

DROP POLICY IF EXISTS exams_student_select_published ON public.examinations;
CREATE POLICY exams_student_select_published ON public.examinations
    FOR SELECT TO gradelens_app
    USING (
        public.app_current_user_role() = 'student'
        AND status IN ('upcoming', 'active', 'completed')
    );

-- 7. Policies: questions
DROP POLICY IF EXISTS questions_teacher_all ON public.questions;
CREATE POLICY questions_teacher_all ON public.questions
    FOR ALL TO gradelens_app
    USING (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1 FROM public.examinations e
            WHERE e.id = questions.examination_id
              AND e.teacher_id = public.app_current_user_id()
        )
    )
    WITH CHECK (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1 FROM public.examinations e
            WHERE e.id = questions.examination_id
              AND e.teacher_id = public.app_current_user_id()
        )
    );

DROP POLICY IF EXISTS questions_student_select ON public.questions;
CREATE POLICY questions_student_select ON public.questions
    FOR SELECT TO gradelens_app
    USING (
        public.app_current_user_role() = 'student'
        AND EXISTS (
            SELECT 1 FROM public.examinations e
            WHERE e.id = questions.examination_id
              AND e.status IN ('upcoming', 'active', 'completed')
        )
    );

-- 8. Policies: reference_answers (TEACHER OWNER ONLY — hidden from students!)
DROP POLICY IF EXISTS reference_answers_teacher_all ON public.reference_answers;
CREATE POLICY reference_answers_teacher_all ON public.reference_answers
    FOR ALL TO gradelens_app
    USING (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1
            FROM public.questions q
            JOIN public.examinations e ON e.id = q.examination_id
            WHERE q.id = reference_answers.question_id
              AND e.teacher_id = public.app_current_user_id()
        )
    )
    WITH CHECK (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1
            FROM public.questions q
            JOIN public.examinations e ON e.id = q.examination_id
            WHERE q.id = reference_answers.question_id
              AND e.teacher_id = public.app_current_user_id()
        )
    );

-- 9. Policies: rubrics (TEACHER OWNER ONLY — hidden from students!)
DROP POLICY IF EXISTS rubrics_teacher_all ON public.rubrics;
CREATE POLICY rubrics_teacher_all ON public.rubrics
    FOR ALL TO gradelens_app
    USING (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1
            FROM public.questions q
            JOIN public.examinations e ON e.id = q.examination_id
            WHERE q.id = rubrics.question_id
              AND e.teacher_id = public.app_current_user_id()
        )
    )
    WITH CHECK (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1
            FROM public.questions q
            JOIN public.examinations e ON e.id = q.examination_id
            WHERE q.id = rubrics.question_id
              AND e.teacher_id = public.app_current_user_id()
        )
    );

-- 10. Policies: answer_sheets
DROP POLICY IF EXISTS sheets_student_select_own ON public.answer_sheets;
CREATE POLICY sheets_student_select_own ON public.answer_sheets
    FOR SELECT TO gradelens_app
    USING (
        public.app_current_user_role() = 'student'
        AND student_id = public.app_current_user_id()
    );

DROP POLICY IF EXISTS sheets_student_insert_own ON public.answer_sheets;
CREATE POLICY sheets_student_insert_own ON public.answer_sheets
    FOR INSERT TO gradelens_app
    WITH CHECK (
        public.app_current_user_role() = 'student'
        AND student_id = public.app_current_user_id()
    );

DROP POLICY IF EXISTS sheets_teacher_select_own_exams ON public.answer_sheets;
CREATE POLICY sheets_teacher_select_own_exams ON public.answer_sheets
    FOR SELECT TO gradelens_app
    USING (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1 FROM public.examinations e
            WHERE e.id = answer_sheets.examination_id
              AND e.teacher_id = public.app_current_user_id()
        )
    );

DROP POLICY IF EXISTS sheets_teacher_update_own_exams ON public.answer_sheets;
CREATE POLICY sheets_teacher_update_own_exams ON public.answer_sheets
    FOR UPDATE TO gradelens_app
    USING (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1 FROM public.examinations e
            WHERE e.id = answer_sheets.examination_id
              AND e.teacher_id = public.app_current_user_id()
        )
    );

-- 11. Policies: extracted_answers
DROP POLICY IF EXISTS extracted_select_scoped ON public.extracted_answers;
CREATE POLICY extracted_select_scoped ON public.extracted_answers
    FOR SELECT TO gradelens_app
    USING (
        EXISTS (
            SELECT 1
            FROM public.answer_sheets s
            JOIN public.examinations e ON e.id = s.examination_id
            WHERE s.id = extracted_answers.answer_sheet_id
              AND (
                  (public.app_current_user_role() = 'student' AND s.student_id = public.app_current_user_id())
                  OR (public.app_current_user_role() = 'teacher' AND e.teacher_id = public.app_current_user_id())
              )
        )
    );

DROP POLICY IF EXISTS extracted_teacher_write ON public.extracted_answers;
CREATE POLICY extracted_teacher_write ON public.extracted_answers
    FOR ALL TO gradelens_app
    USING (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1
            FROM public.answer_sheets s
            JOIN public.examinations e ON e.id = s.examination_id
            WHERE s.id = extracted_answers.answer_sheet_id
              AND e.teacher_id = public.app_current_user_id()
        )
    )
    WITH CHECK (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1
            FROM public.answer_sheets s
            JOIN public.examinations e ON e.id = s.examination_id
            WHERE s.id = extracted_answers.answer_sheet_id
              AND e.teacher_id = public.app_current_user_id()
        )
    );

-- 12. Policies: evaluations (students READ own only; owning teacher writes)
DROP POLICY IF EXISTS evaluations_student_select_own ON public.evaluations;
CREATE POLICY evaluations_student_select_own ON public.evaluations
    FOR SELECT TO gradelens_app
    USING (
        public.app_current_user_role() = 'student'
        AND EXISTS (
            SELECT 1 FROM public.answer_sheets s
            WHERE s.id = evaluations.answer_sheet_id
              AND s.student_id = public.app_current_user_id()
        )
    );

DROP POLICY IF EXISTS evaluations_teacher_all ON public.evaluations;
CREATE POLICY evaluations_teacher_all ON public.evaluations
    FOR ALL TO gradelens_app
    USING (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1
            FROM public.answer_sheets s
            JOIN public.examinations e ON e.id = s.examination_id
            WHERE s.id = evaluations.answer_sheet_id
              AND e.teacher_id = public.app_current_user_id()
        )
    )
    WITH CHECK (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1
            FROM public.answer_sheets s
            JOIN public.examinations e ON e.id = s.examination_id
            WHERE s.id = evaluations.answer_sheet_id
              AND e.teacher_id = public.app_current_user_id()
        )
    );

-- 13. Policies: results (students READ own only; owning teacher writes)
DROP POLICY IF EXISTS results_student_select_own ON public.results;
CREATE POLICY results_student_select_own ON public.results
    FOR SELECT TO gradelens_app
    USING (
        public.app_current_user_role() = 'student'
        AND student_id = public.app_current_user_id()
    );

DROP POLICY IF EXISTS results_teacher_all ON public.results;
CREATE POLICY results_teacher_all ON public.results
    FOR ALL TO gradelens_app
    USING (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1 FROM public.examinations e
            WHERE e.id = results.examination_id
              AND e.teacher_id = public.app_current_user_id()
        )
    )
    WITH CHECK (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1 FROM public.examinations e
            WHERE e.id = results.examination_id
              AND e.teacher_id = public.app_current_user_id()
        )
    );

-- 14. Policies: feedback (students READ own only; owning teacher writes)
DROP POLICY IF EXISTS feedback_student_select_own ON public.feedback;
CREATE POLICY feedback_student_select_own ON public.feedback
    FOR SELECT TO gradelens_app
    USING (
        public.app_current_user_role() = 'student'
        AND EXISTS (
            SELECT 1 FROM public.results r
            WHERE r.id = feedback.result_id
              AND r.student_id = public.app_current_user_id()
        )
    );

DROP POLICY IF EXISTS feedback_teacher_all ON public.feedback;
CREATE POLICY feedback_teacher_all ON public.feedback
    FOR ALL TO gradelens_app
    USING (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1
            FROM public.results r
            JOIN public.examinations e ON e.id = r.examination_id
            WHERE r.id = feedback.result_id
              AND e.teacher_id = public.app_current_user_id()
        )
    )
    WITH CHECK (
        public.app_current_user_role() = 'teacher'
        AND EXISTS (
            SELECT 1
            FROM public.results r
            JOIN public.examinations e ON e.id = r.examination_id
            WHERE r.id = feedback.result_id
              AND e.teacher_id = public.app_current_user_id()
        )
    );
