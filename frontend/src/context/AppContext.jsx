import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  INITIAL_EXAMINATIONS,
  INITIAL_NOTIFICATIONS,
  INITIAL_SUBMISSIONS,
  INITIAL_USERS,
} from '../data/mockData';
import { sumQuestionMarks } from '../utils/formatters';

const STORAGE_KEYS = {
  user: 'gradelens_user',
  users: 'gradelens_users',
  exams: 'gradelens_exams',
  submissions: 'gradelens_submissions',
  notifications: 'gradelens_notifications',
};

function readStorage(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const [user, setUser] = useState(() => readStorage(STORAGE_KEYS.user, null));
  const [users, setUsers] = useState(() => readStorage(STORAGE_KEYS.users, INITIAL_USERS));
  const [examinations, setExaminations] = useState(() =>
    readStorage(STORAGE_KEYS.exams, INITIAL_EXAMINATIONS)
  );
  const [submissions, setSubmissions] = useState(() =>
    readStorage(STORAGE_KEYS.submissions, INITIAL_SUBMISSIONS)
  );
  const [notifications, setNotifications] = useState(() =>
    readStorage(STORAGE_KEYS.notifications, INITIAL_NOTIFICATIONS)
  );
  const [toasts, setToasts] = useState([]);

  useEffect(() => {
    if (user) {
      localStorage.setItem(STORAGE_KEYS.user, JSON.stringify(user));
    } else {
      localStorage.removeItem(STORAGE_KEYS.user);
    }
  }, [user]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.users, JSON.stringify(users));
  }, [users]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.exams, JSON.stringify(examinations));
  }, [examinations]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.submissions, JSON.stringify(submissions));
  }, [submissions]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.notifications, JSON.stringify(notifications));
  }, [notifications]);

  const addToast = useCallback((message, type = 'success') => {
    const id = `t-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev, { id, message, type }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 3400);
  }, []);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  // ---------- Authentication (Frontend Demo Only) ----------
  const login = useCallback(
    ({ email, password, role }) => {
      const normalized = email.trim().toLowerCase();
      const matched = users.find((u) => u.email.toLowerCase() === normalized);
      if (matched) {
        if (matched.password !== password) {
          return { ok: false, error: 'Incorrect password. Demo accounts use Password@123.' };
        }
        const activeUser = role && matched.role !== role ? { ...matched, role } : matched;
        setUser(activeUser);
        addToast(`Welcome back, ${activeUser.name}`);
        return { ok: true, user: activeUser };
      }

      // Allow flexible demo login if user types any valid email/password
      if (password.length < 6) {
        return { ok: false, error: 'Invalid credentials. Check email and password.' };
      }
      const demoUser = {
        id: `DEMO-${Date.now().toString().slice(-4)}`,
        name: normalized.split('@')[0].replace(/[._]/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
        email: normalized,
        role: role || 'teacher',
        institution: 'Demo Institution',
        ...(role === 'student' ? { rollNumber: 'DEMO-01' } : { employeeId: 'FAC-DEMO' }),
      };
      setUser(demoUser);
      addToast(`Signed in to Demo Mode as ${demoUser.role}`);
      return { ok: true, user: demoUser };
    },
    [users, addToast]
  );

  const register = useCallback(
    ({ name, email, password, role, institution }) => {
      const normalized = email.trim().toLowerCase();
      if (users.some((u) => u.email.toLowerCase() === normalized)) {
        return { ok: false, error: 'An account with this email already exists.' };
      }
      const newUser = {
        id: `${role === 'teacher' ? 'T' : 'S'}-${Date.now().toString().slice(-4)}`,
        name: name.trim(),
        email: normalized,
        password,
        role,
        institution: institution.trim(),
        ...(role === 'student'
          ? { rollNumber: `23CS${Math.floor(100 + Math.random() * 900)}` }
          : { employeeId: `FAC-${Math.floor(100 + Math.random() * 900)}` }),
      };
      setUsers((prev) => [...prev, newUser]);
      setUser(newUser);
      addToast('Account created locally (Demo Mode).');
      return { ok: true, user: newUser };
    },
    [users, addToast]
  );

  const logout = useCallback(() => {
    setUser(null);
    addToast('You have been signed out.', 'info');
  }, [addToast]);

  const updateProfile = useCallback(
    (updates) => {
      setUser((prev) => {
        if (!prev) return prev;
        const merged = { ...prev, ...updates };
        setUsers((list) => list.map((u) => (u.id === prev.id ? { ...u, ...updates } : u)));
        return merged;
      });
      addToast('Profile changes saved.');
    },
    [addToast]
  );

  // ---------- Examinations CRUD ----------
  const createExamination = useCallback(
    (examData) => {
      const newExam = {
        id: `EX-${Date.now().toString().slice(-4)}`,
        code: examData.code.trim().toUpperCase(),
        title: examData.title.trim(),
        subject: examData.subject.trim(),
        semester: examData.semester.trim() || 'Semester V',
        examDate: examData.examDate,
        dueDate: examData.dueDate || examData.examDate,
        durationMinutes: Number(examData.durationMinutes) || 60,
        status: examData.status || 'upcoming',
        enrolledStudents: Number(examData.enrolledStudents) || 40,
        description: examData.description.trim(),
        questions: [],
      };
      setExaminations((prev) => [newExam, ...prev]);
      addToast(`Examination "${newExam.title}" created.`);
      return newExam;
    },
    [addToast]
  );

  const updateExamination = useCallback(
    (examId, updates) => {
      setExaminations((prev) =>
        prev.map((exam) => (exam.id === examId ? { ...exam, ...updates } : exam))
      );
      addToast('Examination updated.');
    },
    [addToast]
  );

  // ---------- Question Management ----------
  const addQuestion = useCallback(
    (examId, questionData) => {
      const newQ = {
        id: `Q-${Date.now().toString().slice(-5)}`,
        number: questionData.number.trim(),
        text: questionData.text.trim(),
        maxMarks: Number(questionData.maxMarks),
        referenceAnswer: questionData.referenceAnswer.trim(),
        rubric: questionData.rubric || [],
        keywords: questionData.keywords || [],
      };
      setExaminations((prev) =>
        prev.map((exam) =>
          exam.id === examId ? { ...exam, questions: [...exam.questions, newQ] } : exam
        )
      );
      addToast(`Question ${newQ.number} added.`);
      return newQ;
    },
    [addToast]
  );

  const updateQuestion = useCallback(
    (examId, questionId, updates) => {
      setExaminations((prev) =>
        prev.map((exam) => {
          if (exam.id !== examId) return exam;
          return {
            ...exam,
            questions: exam.questions.map((q) =>
              q.id === questionId ? { ...q, ...updates, maxMarks: Number(updates.maxMarks ?? q.maxMarks) } : q
            ),
          };
        })
      );
      addToast('Question updated.');
    },
    [addToast]
  );

  const deleteQuestion = useCallback(
    (examId, questionId) => {
      setExaminations((prev) =>
        prev.map((exam) =>
          exam.id === examId
            ? { ...exam, questions: exam.questions.filter((q) => q.id !== questionId) }
            : exam
        )
      );
      addToast('Question deleted.', 'info');
    },
    [addToast]
  );

  // ---------- Answer Sheet Upload (Demo Only — No Live OCR Call) ----------
  const submitAnswerSheet = useCallback(
    ({ examId, fileName, fileSize }) => {
      const exam = examinations.find((e) => e.id === examId);
      if (!exam || !user) return null;
      const newSub = {
        id: `SUB-${Date.now().toString().slice(-4)}`,
        examId: exam.id,
        examTitle: exam.title,
        subject: exam.subject,
        studentId: user.id,
        studentName: user.name,
        rollNumber: user.rollNumber || 'DEMO-01',
        submittedAt: new Date().toISOString().slice(0, 10),
        fileName,
        fileSize,
        status: 'pending',
        isDemoData: true,
        teacherApproved: false,
        ocrConfidence: null,
        overallConfidence: null,
        requiresManualReview: false,
        teacherComment: '',
        evaluations: exam.questions.map((q) => ({
          questionId: q.id,
          questionNumber: q.number,
          questionText: q.text,
          referenceAnswer: q.referenceAnswer,
          studentAnswer:
            'Demo placeholder: OCR extraction and AI evaluation are not connected to a live backend in Phase 4.',
          maxMarks: q.maxMarks,
          awardedMarks: 0,
          aiSuggestedMarks: null,
          semanticSimilarity: null,
          keywordCoverage: null,
          conceptCoverage: null,
          matchedKeywords: [],
          missingKeywords: q.keywords || [],
          feedback: ['Pending backend OCR extraction and AI evaluation (Phase 5 integration).'],
          teacherNote: '',
        })),
      };
      setSubmissions((prev) => [newSub, ...prev]);
      setNotifications((prev) => [
        {
          id: `N-${Date.now()}`,
          role: 'teacher',
          title: 'New answer sheet submitted',
          message: `${user.name} uploaded ${fileName} for ${exam.title}.`,
          time: 'Just now',
          read: false,
        },
        ...prev,
      ]);
      addToast('Answer sheet submitted (Demo Mode — awaiting backend evaluation).');
      return newSub;
    },
    [examinations, user, addToast]
  );

  // ---------- Teacher Evaluation Actions ----------
  const updateSubmissionEvaluation = useCallback(
    (submissionId, updater) => {
      setSubmissions((prev) =>
        prev.map((sub) => (sub.id === submissionId ? updater(sub) : sub))
      );
    },
    []
  );

  const saveEvaluationReview = useCallback(
    (submissionId, { evaluations, teacherComment, status, teacherApproved, requiresManualReview }) => {
      updateSubmissionEvaluation(submissionId, (sub) => ({
        ...sub,
        evaluations,
        teacherComment,
        status,
        teacherApproved,
        requiresManualReview,
      }));
      if (status === 'evaluated' && teacherApproved) {
        addToast('Marks approved and saved.');
      } else if (status === 'needs_review') {
        addToast('Flagged for manual review.', 'warning');
      } else {
        addToast('Evaluation draft saved.');
      }
    },
    [updateSubmissionEvaluation, addToast]
  );

  // ---------- Notifications ----------
  const markAllNotificationsRead = useCallback((role) => {
    setNotifications((prev) =>
      prev.map((n) => (n.role === role ? { ...n, read: true } : n))
    );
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
      examinations,
      submissions,
      notifications,
      toasts,
      examTotalsMap,
      login,
      register,
      logout,
      updateProfile,
      createExamination,
      updateExamination,
      addQuestion,
      updateQuestion,
      deleteQuestion,
      submitAnswerSheet,
      saveEvaluationReview,
      markAllNotificationsRead,
      addToast,
      dismissToast,
    }),
    [
      user,
      examinations,
      submissions,
      notifications,
      toasts,
      examTotalsMap,
      login,
      register,
      logout,
      updateProfile,
      createExamination,
      updateExamination,
      addQuestion,
      updateQuestion,
      deleteQuestion,
      submitAnswerSheet,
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
