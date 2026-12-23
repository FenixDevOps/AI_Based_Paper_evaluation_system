import axios from 'axios';

/**
 * Central Axios client wired to the Phase 5 FastAPI backend.
 * Configure VITE_API_BASE_URL in frontend/.env for non-local deployments.
 */
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';

export const TOKEN_KEY = 'gradelens_auth_token';

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000, // OCR + CPU AI evaluation on scanned PDFs can take several seconds
  headers: {
    'Content-Type': 'application/json',
  },
});

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export const AUTH_EXPIRED_EVENT = 'gradelens:auth-expired';

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const reqUrl = String(error?.config?.url || '');
    const isAuthAttempt = reqUrl.includes('/login') || reqUrl.includes('/register');
    if (error?.response?.status === 401 && !isAuthAttempt && localStorage.getItem(TOKEN_KEY)) {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem('gradelens_user');
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT));
      }
    }
    return Promise.reject(error);
  }
);

export function extractApiError(error, fallback = 'Request failed. Please try again.') {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((item) => item.msg || JSON.stringify(item)).join('; ');
  }
  if (error?.code === 'ECONNABORTED') {
    return 'Request timed out while waiting for the backend server. Please try again.';
  }
  if (error?.message === 'Network Error') {
    return 'Cannot reach the backend server. Ensure FastAPI is running on ' + API_BASE_URL;
  }
  return error?.message || fallback;
}

// ---------- Data Mappers (Backend snake_case <-> Phase 4 UI shapes) ----------

export function mapUser(u) {
  if (!u) return null;
  return {
    id: u.id,
    name: u.full_name,
    email: u.email,
    role: u.role,
    institution: u.institution,
    rollNumber: u.role === 'student' ? u.identifier : undefined,
    employeeId: u.role === 'teacher' ? u.identifier : undefined,
    identifier: u.identifier,
    createdAt: u.created_at,
  };
}

export function mapQuestion(q) {
  const rubricObj = q.evaluation_rubric || {};
  const rubricArr = Array.isArray(rubricObj)
    ? rubricObj
    : Object.entries(rubricObj).map(([criterion, maxMarks]) => ({
        criterion,
        maxMarks: Number(maxMarks),
      }));
  return {
    id: q.id,
    examId: q.exam_id,
    number: q.question_number,
    text: q.description,
    maxMarks: Number(q.max_marks),
    referenceAnswer: q.reference_answer,
    rubric: rubricArr,
    keywords: Array.isArray(q.keywords) ? q.keywords : [],
    concepts: Array.isArray(q.concepts) ? q.concepts : [],
  };
}

export function mapExam(e) {
  return {
    id: e.id,
    teacherId: e.teacher_id,
    code: e.code,
    title: e.title,
    subject: e.subject,
    semester: e.semester,
    description: e.description,
    examDate: e.exam_date,
    dueDate: e.due_date || e.exam_date,
    durationMinutes: e.duration_minutes,
    totalMarks: Number(e.total_marks),
    numberOfQuestions: e.number_of_questions,
    enrolledStudents: e.enrolled_students,
    status: e.status,
    questions: Array.isArray(e.questions) ? e.questions.map(mapQuestion) : [],
  };
}

function mapUiStatus(evalStatus, approvalStatus) {
  if (approvalStatus === 'approved') return 'evaluated';
  if (approvalStatus === 'manual_review_required' || evalStatus === 'Manual review required') {
    return 'needs_review';
  }
  // Provisional AI evaluations remain 'pending' until explicitly approved by a teacher
  return 'pending';
}

export function mapResultToSubmission(r) {
  return {
    id: r.submission_id,
    resultId: r.id,
    examId: r.exam_id,
    examTitle: r.exam_title,
    subject: r.subject,
    studentId: r.student_id,
    studentName: r.student_name,
    rollNumber: r.student_roll || `STU-${r.student_id}`,
    submittedAt: r.submitted_at,
    fileName: r.file_name,
    fileSize: r.file_size,
    status: mapUiStatus(r.evaluation_status, r.approval_status),
    ocrStatus: r.ocr_status,
    evaluationStatus: r.evaluation_status,
    approvalStatus: r.approval_status,
    isDemoData: false,
    teacherApproved: r.approval_status === 'approved',
    ocrConfidence: r.ocr_confidence,
    overallConfidence: r.evaluation_confidence,
    requiresManualReview: Boolean(r.requires_manual_review),
    manualReviewReasons: r.manual_review_reasons || [],
    teacherComment: r.teacher_comment || '',
    approvedAt: r.approved_at || null,
    modifiedByTeacherId: r.modified_by_teacher_id || null,
    auditHistory: r.audit_history || [],
    aiTotalMarks: Number(r.ai_total_marks),
    evaluations: (r.question_wise_marks || []).map((q) => ({
      questionId: q.question_id,
      questionNumber: q.question_number,
      questionText: q.question_text,
      referenceAnswer: q.reference_answer,
      studentAnswer: q.student_answer,
      maxMarks: Number(q.max_marks),
      awardedMarks: Number(q.awarded_marks),
      aiSuggestedMarks: Number(q.original_ai_marks ?? q.awarded_marks),
      semanticSimilarity: q.similarity_score,
      keywordCoverage: q.keyword_coverage,
      conceptCoverage: q.concept_coverage,
      matchedKeywords: q.matched_keywords || [],
      missingKeywords: q.missing_keywords || [],
      rubricEvaluation: q.rubric_evaluation || {},
      feedback: q.feedback || [],
      teacherNote: q.teacher_note || '',
    })),
  };
}

export function mapPendingSubmission(s) {
  return {
    id: s.id,
    resultId: null,
    examId: s.exam_id,
    examTitle: s.exam_title,
    subject: s.subject,
    studentId: s.student_id,
    studentName: s.student_name,
    rollNumber: s.student_roll || `STU-${s.student_id}`,
    submittedAt: s.submitted_at,
    fileName: s.original_filename,
    fileSize: s.file_size,
    status:
      s.evaluation_status === 'Manual review required'
        ? 'needs_review'
        : s.evaluation_status === 'Evaluation completed'
        ? 'evaluated'
        : 'pending',
    ocrStatus: s.ocr_status,
    evaluationStatus: s.evaluation_status,
    approvalStatus: 'pending',
    isDemoData: false,
    teacherApproved: false,
    storagePath: s.storage_path || '',
    ocrConfidence: s.ocr_confidence,
    ocrCleanedText: s.ocr_cleaned_text || '',
    overallConfidence: null,
    requiresManualReview: s.evaluation_status === 'Manual review required',
    manualReviewReasons: s.error_message ? [s.error_message] : [],
    teacherComment: '',
    evaluations: [],
  };
}
