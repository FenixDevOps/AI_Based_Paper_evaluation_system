import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  AUTH_EXPIRED_EVENT,
  TOKEN_KEY,
  apiClient,
  extractApiError,
  mapExam,
  mapPendingSubmission,
  mapQuestion,
  mapResultToSubmission,
  mapUser,
} from '../services/api';
import { sumQuestionMarks } from '../utils/formatters';

const USER_KEY = 'gradelens_user';

const EMPTY_ANALYTICS = {
  total_results: 0,
  marks_distribution: [
    { range: '0–20%', count: 0 },
    { range: '21–40%', count: 0 },
    { range: '41–60%', count: 0 },
    { range: '61–80%', count: 0 },
    { range: '81–100%', count: 0 },
  ],
  subject_performance: [],
  exam_comparison: [],
  student_performance: [],
};

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const token = localStorage.getItem(TOKEN_KEY);
      const raw = localStorage.getItem(USER_KEY);
      return token && raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [authLoading, setAuthLoading] = useState(() => Boolean(localStorage.getItem(TOKEN_KEY)));
  const [dataLoading, setDataLoading] = useState(false);
  const [apiConnected, setApiConnected] = useState(null);
  const [examinations, setExaminations] = useState([]);
  const [submissions, setSubmissions] = useState([]);
  const [analytics, setAnalytics] = useState(EMPTY_ANALYTICS);
  const [notifications, setNotifications] = useState([]);
  const [toasts, setToasts] = useState([]);

  const addToast = useCallback((message, type = 'success') => {
    const id = `t-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev, { id, message, type }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 3800);
  }, []);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const pushNotification = useCallback((role, title, message) => {
    setNotifications((prev) => [
      {
        id: `N-${Date.now()}-${Math.random().toString(36).slice(2, 5)}`,
        role,
        title,
        message,
        time: 'Just now',
        read: false,
      },
      ...prev.slice(0, 19),
    ]);
  }, []);

  const refreshData = useCallback(async (activeUser) => {
    const current = activeUser || user;
    if (!current) {
      setExaminations([]);
      setSubmissions([]);
      setAnalytics(EMPTY_ANALYTICS);
      return;
    }
    setDataLoading(true);
    try {
      const requests = [
        apiClient.get('/exams', { params: { limit: 200 } }),
        apiClient.get('/submissions'),
        apiClient.get('/results'),
      ];
      if (current.role === 'teacher') {
        requests.push(apiClient.get('/analytics/summary'));
      }
      const responses = await Promise.all(requests);
      const examItems = responses[0].data?.items || [];
      const subItems = responses[1].data || [];
      const resultItems = responses[2].data || [];

      setExaminations(examItems.map(mapExam));

      const resultBySubmissionId = new Map();
      const mappedResults = resultItems.map((r) => {
        const mapped = mapResultToSubmission(r);
        resultBySubmissionId.set(r.submission_id, mapped);
        return mapped;
      });

      const pendingMapped = subItems
        .filter((s) => !resultBySubmissionId.has(s.id))
        .map(mapPendingSubmission);

      setSubmissions(
        [...mappedResults, ...pendingMapped].sort((a, b) =>
          String(b.submittedAt || '').localeCompare(String(a.submittedAt || ''))
        )
      );

      if (current.role === 'teacher' && responses[3]?.data) {
        setAnalytics(responses[3].data);
      } else {
        setAnalytics(EMPTY_ANALYTICS);
      }
      setApiConnected(true);
    } catch (error) {
      if (error?.response?.status === 401) {
        setUser(null);
      } else {
        setApiConnected(false);
        addToast(extractApiError(error, 'Failed to load workspace data.'), 'error');
      }
    } finally {
      setDataLoading(false);
    }
  }, [user, addToast]);

  // Sync React state immediately when Axios detects an expired JWT (HTTP 401)
  useEffect(() => {
    const handleAuthExpired = () => {
      setUser(null);
      setExaminations([]);
      setSubmissions([]);
      setAnalytics(EMPTY_ANALYTICS);
      addToast('Your session has expired. Please sign in again.', 'warning');
    };
    window.addEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
  }, [addToast]);

  // Initial health check + session restore from JWT token
  useEffect(() => {
    let cancelled = false;
    async function bootstrap() {
      try {
        await apiClient.get('/health');
        if (!cancelled) setApiConnected(true);
      } catch {
        if (!cancelled) setApiConnected(false);
      }

      const token = localStorage.getItem(TOKEN_KEY);
      if (!token) {
        if (!cancelled) setAuthLoading(false);
        return;
      }

      try {
        const { data } = await apiClient.get('/me');
        if (cancelled) return;
        const mapped = mapUser(data);
        setUser(mapped);
        localStorage.setItem(USER_KEY, JSON.stringify(mapped));
        await refreshData(mapped);
      } catch {
        if (!cancelled) {
          localStorage.removeItem(TOKEN_KEY);
          localStorage.removeItem(USER_KEY);
          setUser(null);
        }
      } finally {
        if (!cancelled) setAuthLoading(false);
      }
    }
    bootstrap();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ---------- Authentication ----------
  const login = useCallback(
    async ({ email, password, role }) => {
      try {
        const { data } = await apiClient.post('/login', {
          email: email.trim().toLowerCase(),
          password,
        });
        const mapped = mapUser(data.user);
        localStorage.setItem(TOKEN_KEY, data.access_token);
        localStorage.setItem(USER_KEY, JSON.stringify(mapped));
        setUser(mapped);
        setApiConnected(true);
        await refreshData(mapped);
        if (role && mapped.role !== role) {
          addToast(
            `Signed in as ${mapped.role === 'teacher' ? 'Teacher' : 'Student'} (verified by your account).`,
            'info'
          );
        } else {
          addToast(`Welcome back, ${mapped.name}`);
        }
        return { ok: true, user: mapped };
      } catch (error) {
        return { ok: false, error: extractApiError(error, 'Invalid email or password.') };
      }
    },
    [addToast, refreshData]
  );

  const register = useCallback(
    async ({ name, email, password, role, institution }) => {
      try {
        const { data } = await apiClient.post('/register', {
          full_name: name.trim(),
          email: email.trim().toLowerCase(),
          password,
          role,
          institution: institution.trim(),
        });
        const mapped = mapUser(data.user);
        localStorage.setItem(TOKEN_KEY, data.access_token);
        localStorage.setItem(USER_KEY, JSON.stringify(mapped));
        setUser(mapped);
        setApiConnected(true);
        await refreshData(mapped);
        addToast('Account created and signed in.');
        return { ok: true, user: mapped };
      } catch (error) {
        return { ok: false, error: extractApiError(error, 'Registration failed.') };
      }
    },
    [addToast, refreshData]
  );

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    setUser(null);
    setExaminations([]);
    setSubmissions([]);
    setAnalytics(EMPTY_ANALYTICS);
    addToast('You have been signed out.', 'info');
  }, [addToast]);

  const updateProfile = useCallback(
    async (updates) => {
      try {
        const { data } = await apiClient.put('/profile', {
          full_name: updates.name,
          email: updates.email,
          institution: updates.institution,
        });
        const mapped = mapUser(data);
        setUser(mapped);
        localStorage.setItem(USER_KEY, JSON.stringify(mapped));
        addToast('Profile changes saved.');
        return { ok: true, user: mapped };
      } catch (error) {
        const msg = extractApiError(error, 'Failed to update profile.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast]
  );

  // ---------- Examinations CRUD ----------
  const createExamination = useCallback(
    async (examData) => {
      try {
        const { data } = await apiClient.post('/exams', {
          code: examData.code.trim().toUpperCase(),
          title: examData.title.trim(),
          subject: examData.subject.trim(),
          semester: examData.semester.trim() || 'Semester V',
          description: examData.description.trim(),
          exam_date: examData.examDate,
          due_date: examData.dueDate || examData.examDate,
          duration_minutes: Number(examData.durationMinutes) || 60,
          enrolled_students: Number(examData.enrolledStudents) || 0,
          status: examData.status || 'upcoming',
        });
        const mapped = mapExam(data);
        setExaminations((prev) => [mapped, ...prev]);
        addToast(`Examination "${mapped.title}" created.`);
        return { ok: true, exam: mapped };
      } catch (error) {
        const msg = extractApiError(error, 'Failed to create examination.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast]
  );

  const updateExamination = useCallback(
    async (examId, updates) => {
      try {
        const { data } = await apiClient.put(`/exams/${examId}`, {
          code: updates.code?.trim().toUpperCase(),
          title: updates.title?.trim(),
          subject: updates.subject?.trim(),
          semester: updates.semester?.trim(),
          description: updates.description?.trim(),
          exam_date: updates.examDate,
          due_date: updates.dueDate || updates.examDate,
          duration_minutes: Number(updates.durationMinutes) || 60,
          enrolled_students: Number(updates.enrolledStudents) || 0,
          status: updates.status,
        });
        const mapped = mapExam(data);
        setExaminations((prev) => prev.map((e) => (String(e.id) === String(examId) ? mapped : e)));
        addToast('Examination updated.');
        return { ok: true, exam: mapped };
      } catch (error) {
        const msg = extractApiError(error, 'Failed to update examination.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast]
  );

  const deleteExamination = useCallback(
    async (examId) => {
      try {
        await apiClient.delete(`/exams/${examId}`);
        setExaminations((prev) => prev.filter((e) => String(e.id) !== String(examId)));
        addToast('Examination deleted.', 'info');
        return { ok: true };
      } catch (error) {
        const msg = extractApiError(error, 'Failed to delete examination.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast]
  );

  // ---------- Question Management ----------
  const addQuestion = useCallback(
    async (examId, questionData) => {
      try {
        const rubricObj = {};
        (questionData.rubric || []).forEach((r) => {
          rubricObj[r.criterion.trim()] = Number(r.maxMarks);
        });
        const { data } = await apiClient.post('/questions', {
          exam_id: String(examId),
          question_number: questionData.number.trim(),
          description: questionData.text.trim(),
          max_marks: Number(questionData.maxMarks),
          reference_answer: questionData.referenceAnswer.trim(),
          evaluation_rubric: rubricObj,
          keywords: questionData.keywords || [],
          concepts: questionData.concepts || [],
        });
        const newQ = mapQuestion(data);
        setExaminations((prev) =>
          prev.map((exam) =>
            String(exam.id) === String(examId)
              ? { ...exam, questions: [...exam.questions, newQ] }
              : exam
          )
        );
        addToast(`Question ${newQ.number} added.`);
        return { ok: true, question: newQ };
      } catch (error) {
        const msg = extractApiError(error, 'Failed to add question.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast]
  );

  const updateQuestion = useCallback(
    async (examId, questionId, updates) => {
      try {
        const rubricObj = {};
        (updates.rubric || []).forEach((r) => {
          rubricObj[r.criterion.trim()] = Number(r.maxMarks);
        });
        const { data } = await apiClient.put(`/questions/${questionId}`, {
          question_number: updates.number?.trim(),
          description: updates.text?.trim(),
          max_marks: Number(updates.maxMarks),
          reference_answer: updates.referenceAnswer?.trim(),
          evaluation_rubric: rubricObj,
          keywords: updates.keywords || [],
          concepts: updates.concepts || [],
        });
        const mapped = mapQuestion(data);
        setExaminations((prev) =>
          prev.map((exam) =>
            String(exam.id) === String(examId)
              ? {
                  ...exam,
                  questions: exam.questions.map((q) =>
                    String(q.id) === String(questionId) ? mapped : q
                  ),
                }
              : exam
          )
        );
        addToast('Question updated.');
        return { ok: true, question: mapped };
      } catch (error) {
        const msg = extractApiError(error, 'Failed to update question.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast]
  );

  const deleteQuestion = useCallback(
    async (examId, questionId) => {
      try {
        await apiClient.delete(`/questions/${questionId}`);
        setExaminations((prev) =>
          prev.map((exam) =>
            String(exam.id) === String(examId)
              ? {
                  ...exam,
                  questions: exam.questions.filter((q) => String(q.id) !== String(questionId)),
                }
              : exam
          )
        );
        addToast('Question deleted.', 'info');
        return { ok: true };
      } catch (error) {
        const msg = extractApiError(error, 'Failed to delete question.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast]
  );

  // ---------- Answer Sheet Upload (Real Backend Multipart Upload) ----------
  const submitAnswerSheet = useCallback(
    async ({ examId, file, onProgress }) => {
      const formData = new FormData();
      formData.append('exam_id', String(examId));
      formData.append('file', file);
      try {
        const { data } = await apiClient.post('/upload', formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
          onUploadProgress: (evt) => {
            if (evt.total && onProgress) {
              onProgress(Math.round((evt.loaded / evt.total) * 100));
            }
          },
        });
        const mapped = mapPendingSubmission(data);
        setSubmissions((prev) => [mapped, ...prev.filter((s) => s.id !== mapped.id)]);
        pushNotification(
          'teacher',
          'New answer sheet submitted',
          `${mapped.studentName} uploaded ${mapped.fileName} for ${mapped.examTitle}.`
        );
        addToast('Answer sheet uploaded successfully.');
        return { ok: true, submission: mapped };
      } catch (error) {
        const msg = extractApiError(error, 'Upload failed.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast, pushNotification]
  );

  // ---------- Run Real Phase 3 OCR Only (Teacher) ----------
  const runOcr = useCallback(
    async (submissionId, { forceOcr = false } = {}) => {
      try {
        const { data } = await apiClient.post(`/ocr/${submissionId}`, null, {
          params: { force_ocr: forceOcr },
        });
        setSubmissions((prev) =>
          prev.map((s) =>
            String(s.id) === String(submissionId)
              ? {
                  ...s,
                  ocrStatus: data.ocr_status,
                  ocrConfidence: data.ocr_confidence,
                  ocrCleanedText: data.cleaned_text || '',
                  requiresManualReview: Boolean(data.requires_manual_review),
                  manualReviewReasons: data.manual_review_reasons || [],
                }
              : s
          )
        );
        addToast(
          data.requires_manual_review
            ? 'OCR completed — manual review recommended.'
            : 'OCR text extraction completed.'
        );
        return { ok: true, data };
      } catch (error) {
        const msg = extractApiError(error, 'OCR extraction failed.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast]
  );

  const getSubmissionDownloadUrl = useCallback(
    async (submissionId) => {
      try {
        const { data } = await apiClient.get(`/submissions/${submissionId}/download-url`, {
          params: { expires_in: 300 },
        });
        return { ok: true, url: data.signed_url };
      } catch (error) {
        const msg = extractApiError(error, 'Could not open original file.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast]
  );

  // ---------- Run Real Phase 3 OCR + Phase 1 AI Evaluation ----------
  const runEvaluation = useCallback(
    async (submissionId, { forceOcr = false } = {}) => {
      try {
        const { data } = await apiClient.post('/evaluate', {
          submission_id: String(submissionId),
          force_ocr: forceOcr,
        });
        const mapped = mapResultToSubmission(data);
        setSubmissions((prev) => [mapped, ...prev.filter((s) => s.id !== mapped.id)]);
        if (user?.role === 'teacher') {
          try {
            const analyticsResp = await apiClient.get('/analytics/summary');
            setAnalytics(analyticsResp.data);
          } catch {
            // non-blocking
          }
        }
        addToast('OCR extraction and AI evaluation completed.');
        return { ok: true, submission: mapped };
      } catch (error) {
        const msg = extractApiError(error, 'Evaluation failed.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [addToast, user?.role]
  );

  // ---------- Teacher Evaluation Review & Approval ----------
  const saveEvaluationReview = useCallback(
    async (submissionId, { evaluations, teacherComment, status, teacherApproved }) => {
      const target = submissions.find((s) => String(s.id) === String(submissionId));
      if (!target || !target.resultId) {
        addToast('Run OCR & AI evaluation before approving marks.', 'warning');
        return { ok: false, error: 'Submission has not been evaluated yet.' };
      }
      const approvalStatus = teacherApproved
        ? 'approved'
        : status === 'needs_review'
        ? 'manual_review_required'
        : 'pending';

      try {
        const { data } = await apiClient.put(`/results/${target.resultId}`, {
          question_marks: evaluations.map((e) => ({
            question_id: String(e.questionId),
            awarded_marks: Number(e.awardedMarks),
            teacher_note: e.teacherNote || '',
          })),
          teacher_comment: teacherComment || '',
          approval_status: approvalStatus,
        });
        const mapped = mapResultToSubmission(data);
        setSubmissions((prev) => prev.map((s) => (s.id === mapped.id ? mapped : s)));
        if (user?.role === 'teacher') {
          try {
            const analyticsResp = await apiClient.get('/analytics/summary');
            setAnalytics(analyticsResp.data);
          } catch {
            // non-blocking
          }
        }
        if (approvalStatus === 'approved') {
          addToast('Marks approved and saved.');
        } else if (approvalStatus === 'manual_review_required') {
          addToast('Flagged for manual review.', 'warning');
        } else {
          addToast('Evaluation changes saved.');
        }
        return { ok: true, submission: mapped };
      } catch (error) {
        const msg = extractApiError(error, 'Failed to save review.');
        addToast(msg, 'error');
        return { ok: false, error: msg };
      }
    },
    [submissions, addToast, user?.role]
  );

  // ---------- Notifications ----------
  const markAllNotificationsRead = useCallback((role) => {
    setNotifications((prev) => prev.map((n) => (n.role === role ? { ...n, read: true } : n)));
  }, []);

  const examTotalsMap = useMemo(() => {
    const map = {};
    examinations.forEach((exam) => {
      map[exam.id] = sumQuestionMarks(exam.questions);
    });
    return map;
  }, [examinations]);

  const value = useMemo(
    () => ({
      user,
      authLoading,
      dataLoading,
      apiConnected,
      examinations,
      submissions,
      analytics,
      notifications,
      toasts,
      examTotalsMap,
      refreshData,
      login,
      register,
      logout,
      updateProfile,
      createExamination,
      updateExamination,
      deleteExamination,
      addQuestion,
      updateQuestion,
      deleteQuestion,
      submitAnswerSheet,
      runOcr,
      getSubmissionDownloadUrl,
      runEvaluation,
      saveEvaluationReview,
      markAllNotificationsRead,
      addToast,
      dismissToast,
    }),
    [
      user,
      authLoading,
      dataLoading,
      apiConnected,
      examinations,
      submissions,
      analytics,
      notifications,
      toasts,
      examTotalsMap,
      refreshData,
      login,
      register,
      logout,
      updateProfile,
      createExamination,
      updateExamination,
      deleteExamination,
      addQuestion,
      updateQuestion,
      deleteQuestion,
      submitAnswerSheet,
      runOcr,
      getSubmissionDownloadUrl,
      runEvaluation,
      saveEvaluationReview,
      markAllNotificationsRead,
      addToast,
      dismissToast,
    ]
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error('useApp must be used inside AppProvider');
  }
  return ctx;
}
