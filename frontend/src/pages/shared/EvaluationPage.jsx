import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  FileText,
  Info,
  Save,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import {
  calculateGrade,
  calculatePercentage,
  formatDate,
  sumAwardedMarks,
  sumQuestionMarks,
} from '../../utils/formatters';
import {
  EmptyState,
  PageTitle,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
} from '../../components/common';

function MetricBar({ label, value }) {
  if (value === null || value === undefined) {
    return (
      <div>
        <div className="flex items-center justify-between text-[11px] text-ink-muted mb-1">
          <span>{label}</span>
          <span>Pending</span>
        </div>
        <div className="h-1.5 rounded-full bg-slate-200" />
      </div>
    );
  }
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  const color = pct >= 75 ? 'bg-status-success' : pct >= 50 ? 'bg-brand-600' : 'bg-status-warning';
  return (
    <div>
      <div className="flex items-center justify-between text-[11px] mb-1">
        <span className="text-ink-muted">{label}</span>
        <span className="font-semibold tabular-nums text-navy-900">{pct}%</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-slate-200">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function EvaluationPage() {
  const { user, submissions, saveEvaluationReview, runOcr, runEvaluation, getSubmissionDownloadUrl } = useApp();
  const isTeacher = user?.role === 'teacher';
  const [searchParams, setSearchParams] = useSearchParams();

  const [statusFilter, setStatusFilter] = useState(searchParams.get('filter') || 'all');
  const [ocrRunning, setOcrRunning] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [saving, setSaving] = useState(false);

  const visibleSubmissions = useMemo(() => {
    const base = isTeacher
      ? submissions
      : submissions.filter((s) => String(s.studentId) === String(user?.id));
    if (statusFilter === 'all') return base;
    return base.filter((s) => s.status === statusFilter);
  }, [isTeacher, submissions, user?.id, statusFilter]);

  const initialSubId =
    searchParams.get('submission') || visibleSubmissions[0]?.id || '';
  const [selectedId, setSelectedId] = useState(initialSubId);

  useEffect(() => {
    const paramSub = searchParams.get('submission');
    if (paramSub) {
      setSelectedId(paramSub);
    } else if (!visibleSubmissions.some((s) => String(s.id) === String(selectedId))) {
      setSelectedId(visibleSubmissions[0]?.id || '');
    }
  }, [searchParams, visibleSubmissions, selectedId]);

  const activeSub =
    submissions.find(
      (s) => String(s.id) === String(selectedId) && (isTeacher || String(s.studentId) === String(user?.id))
    ) ||
    visibleSubmissions[0] ||
    null;

  const [draftEvals, setDraftEvals] = useState([]);
  const [draftComment, setDraftComment] = useState('');

  useEffect(() => {
    if (activeSub) {
      setDraftEvals(activeSub.evaluations.map((e) => ({ ...e })));
      setDraftComment(activeSub.teacherComment || '');
    } else {
      setDraftEvals([]);
      setDraftComment('');
    }
  }, [activeSub]);

  const handleMarkChange = (idx, rawValue, maxMarks) => {
    const parsed = rawValue === '' ? 0 : Number(rawValue);
    const bounded = Math.max(0, Math.min(maxMarks, Number.isNaN(parsed) ? 0 : parsed));
    setDraftEvals((prev) =>
      prev.map((item, i) => (i === idx ? { ...item, awardedMarks: bounded } : item))
    );
  };

  const handleNoteChange = (idx, value) => {
    setDraftEvals((prev) =>
      prev.map((item, i) => (i === idx ? { ...item, teacherNote: value } : item))
    );
  };

  const totalAwarded = sumAwardedMarks(draftEvals);
  const totalMax = sumQuestionMarks(draftEvals);
  const percentage = calculatePercentage(totalAwarded, totalMax);
  const grade = calculateGrade(percentage);

  const handleAction = async (mode) => {
    if (!activeSub) return;
    setSaving(true);
    if (mode === 'approve') {
      await saveEvaluationReview(activeSub.id, {
        evaluations: draftEvals,
        teacherComment: draftComment,
        status: 'evaluated',
        teacherApproved: true,
        requiresManualReview: false,
      });
    } else if (mode === 'review') {
      await saveEvaluationReview(activeSub.id, {
        evaluations: draftEvals,
        teacherComment: draftComment,
        status: 'needs_review',
        teacherApproved: false,
        requiresManualReview: true,
      });
    } else {
      await saveEvaluationReview(activeSub.id, {
        evaluations: draftEvals,
        teacherComment: draftComment,
        status: activeSub.status,
        teacherApproved: activeSub.teacherApproved,
        requiresManualReview: activeSub.requiresManualReview,
      });
    }
    setSaving(false);
  };

  const handleRunOcrOnly = async () => {
    if (!activeSub) return;
    setOcrRunning(true);
    await runOcr(activeSub.id);
    setOcrRunning(false);
  };

  const handleOpenOriginal = async () => {
    if (!activeSub) return;
    const res = await getSubmissionDownloadUrl(activeSub.id);
    if (res?.ok && res.url) {
      window.open(res.url, '_blank', 'noopener,noreferrer');
    }
  };

  const handleRunEvaluation = async () => {
    if (!activeSub) return;
    setEvaluating(true);
    await runEvaluation(activeSub.id);
    setEvaluating(false);
  };

  return (
    <div>
      <PageTitle
        title={isTeacher ? 'AI Evaluation Review' : 'My Evaluations & Feedback'}
        subtitle={
          isTeacher
            ? 'Inspect AI-generated rubric evidence, adjust marks where needed, add comments, and approve results.'
            : 'Review question-wise marks, concept indicators, and evaluation feedback for your submitted sheets.'
        }
      />

      <div className="mb-5 flex items-start gap-2.5 rounded-md border border-blue-200 bg-brand-50 px-4 py-2.5 text-xs text-brand-800">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
        <p>
          <strong>Live OCR &amp; AI Evaluation:</strong> Scores and feedback below are generated directly by the Phase 3 EasyOCR/PyMuPDF pipeline and the Phase 1 rubric-based AI evaluation engine.
        </p>
      </div>

      {/* Filter pills */}
      <div className="mb-4 flex flex-wrap items-center gap-1.5">
        {[
          { key: 'all', label: 'All' },
          { key: 'needs_review', label: 'Manual Review' },
          { key: 'pending', label: 'Pending' },
          { key: 'evaluated', label: 'Evaluated' },
        ].map((f) => (
          <button
            key={f.key}
            type="button"
            onClick={() => {
              setStatusFilter(f.key);
              const next = new URLSearchParams(searchParams);
              next.delete('submission');
              if (f.key === 'all') next.delete('filter');
              else next.set('filter', f.key);
              setSearchParams(next, { replace: true });
            }}
            className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              statusFilter === f.key
                ? 'bg-navy-900 text-white'
                : 'bg-white border border-slate-200 text-ink-muted hover:bg-slate-50 hover:text-navy-900'
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {visibleSubmissions.length === 0 ? (
        <EmptyState
          title="No evaluations in this view"
          message={
            isTeacher
              ? 'Try switching the status filter to inspect other submissions.'
              : 'You have no submitted answer sheets matching this filter yet.'
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12 items-start">
          {/* Left list of submissions */}
          <div className="surface-card xl:col-span-4 overflow-hidden">
            <div className="border-b border-slate-200 px-4 py-3">
              <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                Submissions ({visibleSubmissions.length})
              </p>
            </div>
            <div className="divide-y divide-slate-100 max-h-[680px] overflow-y-auto">
              {visibleSubmissions.map((sub) => {
                const subObt = sumAwardedMarks(sub.evaluations);
                const subMax = sumQuestionMarks(sub.evaluations);
                const isSelected = activeSub?.id === sub.id;
                return (
                  <button
                    key={sub.id}
                    type="button"
                    onClick={() => setSelectedId(sub.id)}
                    className={`w-full text-left px-4 py-3.5 transition-colors border-l-[3px] ${
                      isSelected
                        ? 'border-l-brand-600 bg-brand-50/50'
                        : 'border-l-transparent hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-semibold text-navy-900 truncate">
                        {isTeacher ? sub.studentName : sub.subject}
                      </p>
                      <StatusBadge status={sub.status} />
                    </div>
                    <p className="mt-0.5 text-xs text-ink-muted truncate">
                      {isTeacher ? `${sub.rollNumber} · ${sub.subject}` : sub.examTitle}
                    </p>
                    <div className="mt-2 flex items-center justify-between text-xs">
                      <span className="text-ink-muted">{formatDate(sub.submittedAt)}</span>
                      <span className="font-semibold tabular-nums text-navy-900">
                        {subObt} / {subMax}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Right detail workspace */}
          {activeSub && (
            <div className="xl:col-span-8 space-y-5">
              {/* Header summary card */}
              <div className="surface-card p-5">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-base font-semibold text-navy-900">
                        {activeSub.examTitle}
                      </h2>
                      <StatusBadge status={activeSub.status} />
                      {activeSub.resultId && (
                        activeSub.teacherApproved ? (
                          <span className="rounded border border-green-200 bg-green-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-green-700">
                            Approved
                          </span>
                        ) : (
                          <span className="rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-800">
                            Provisional AI
                          </span>
                        )
                      )}
                    </div>
                    <p className="mt-1 text-xs text-ink-muted">
                      {activeSub.studentName} ({activeSub.rollNumber}) · Submitted {formatDate(activeSub.submittedAt)} · File:{' '}
                      <span className="inline-flex items-center gap-1 font-medium text-ink-main">
                        <FileText className="h-3 w-3" />
                        {activeSub.fileName}
                      </span>
                      <button
                        type="button"
                        onClick={handleOpenOriginal}
                        className="ml-2 inline-flex items-center gap-1 font-medium text-brand-600 hover:text-brand-700"
                      >
                        <ExternalLink className="h-3 w-3" />
                        View Original Sheet
                      </button>
                    </p>
                    {activeSub.ocrConfidence !== null && (
                      <p className="mt-1 text-xs text-ink-muted">
                        OCR Confidence:{' '}
                        <span className="font-medium text-navy-900">
                          {Math.round(activeSub.ocrConfidence * 100)}%
                        </span>{' '}
                        · Evaluation Confidence:{' '}
                        <span className="font-medium text-navy-900">
                          {activeSub.overallConfidence !== null
                            ? `${Math.round(activeSub.overallConfidence * 100)}%`
                            : 'Pending'}
                        </span>
                        {activeSub.resultId && isTeacher && (
                          <>
                            {' '}· Original AI Total:{' '}
                            <span className="font-medium text-navy-900 tabular-nums">
                              {activeSub.aiTotalMarks} / {totalMax}
                            </span>
                          </>
                        )}
                        {activeSub.approvedAt && (
                          <>
                            {' '}· Approved:{' '}
                            <span className="font-medium text-navy-900">
                              {formatDate(activeSub.approvedAt)}
                            </span>
                          </>
                        )}
                      </p>
                    )}
                    {isTeacher && activeSub.manualReviewReasons && activeSub.manualReviewReasons.length > 0 && (
                      <div className="mt-3 rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900">
                        <p className="font-semibold mb-1">Review Flags</p>
                        <ul className="list-disc pl-4 space-y-0.5">
                          {activeSub.manualReviewReasons.map((reason, ri) => (
                            <li key={ri}>{reason}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>

                  <div className="flex items-center gap-4 shrink-0 rounded-md border border-slate-200 bg-slate-50 px-4 py-2.5">
                    <div className="text-right">
                      <p className="text-[11px] font-medium uppercase tracking-wide text-ink-muted">Total</p>
                      <p className="text-lg font-semibold tabular-nums text-navy-900">
                        {totalAwarded} / {totalMax}
                      </p>
                    </div>
                    <div className="h-8 w-px bg-slate-200" />
                    <div className="text-center">
                      <p className="text-[11px] font-medium uppercase tracking-wide text-ink-muted">Grade</p>
                      <p className="text-lg font-semibold text-brand-600">{grade}</p>
                    </div>
                  </div>
                </div>
              </div>

              {/* Pending submission trigger */}
              {!activeSub.resultId && (
                <div className="surface-card p-6 space-y-4">
                  <div className="text-center space-y-2">
                    <p className="text-sm font-semibold text-navy-900">
                      {isTeacher
                        ? 'This answer sheet has not been evaluated yet.'
                        : 'Pending Teacher Evaluation'}
                    </p>
                    <p className="text-xs text-ink-muted">
                      {isTeacher
                        ? 'Extract text with the Phase 3 OCR engine first, or run OCR and Phase 1 AI evaluation together.'
                        : 'Your uploaded answer sheet is awaiting OCR extraction, AI evaluation, and teacher approval.'}
                    </p>
                    {isTeacher && (
                      <div className="flex flex-wrap items-center justify-center gap-2 pt-2">
                        <SecondaryButton onClick={handleRunOcrOnly} disabled={ocrRunning || evaluating}>
                          {ocrRunning ? 'Running OCR...' : 'Run OCR Only'}
                        </SecondaryButton>
                        <PrimaryButton onClick={handleRunEvaluation} disabled={evaluating || ocrRunning}>
                          {evaluating ? 'Running OCR & AI Evaluation...' : 'Run OCR & AI Evaluation'}
                        </PrimaryButton>
                      </div>
                    )}
                  </div>

                  {isTeacher && activeSub.ocrCleanedText && (
                    <div className="rounded-md border border-slate-200 bg-slate-50 p-3.5 text-left">
                      <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
                        Extracted OCR Text Preview ({activeSub.ocrStatus})
                      </p>
                      <pre className="whitespace-pre-wrap text-xs text-ink-main font-sans leading-relaxed max-h-56 overflow-y-auto">
                        {activeSub.ocrCleanedText}
                      </pre>
                    </div>
                  )}
                </div>
              )}

              {/* Question-wise breakdown */}
              {draftEvals.map((ev, idx) => (
                <div key={ev.questionId} className="surface-card p-5 space-y-4">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between border-b border-slate-100 pb-3">
                    <div className="min-w-0">
                      <span className="inline-block rounded bg-navy-900 px-2 py-0.5 text-xs font-semibold text-white mr-2">
                        {ev.questionNumber}
                      </span>
                      <span className="text-sm font-semibold text-navy-900">{ev.questionText}</span>
                    </div>
                    <div className="flex flex-col items-end gap-1 shrink-0">
                      {isTeacher ? (
                        <div className="flex items-center gap-1.5">
                          <label htmlFor={`marks-${ev.questionId}`} className="text-xs text-ink-muted">
                            Marks:
                          </label>
                          <input
                            id={`marks-${ev.questionId}`}
                            type="number"
                            min="0"
                            max={ev.maxMarks}
                            step="0.5"
                            value={ev.awardedMarks}
                            onChange={(e) => handleMarkChange(idx, e.target.value, ev.maxMarks)}
                            className="form-input w-20 py-1 text-right font-semibold tabular-nums"
                          />
                          <span className="text-xs font-medium text-ink-muted">/ {ev.maxMarks}</span>
                        </div>
                      ) : (
                        <span className="rounded border border-brand-200 bg-brand-50 px-2.5 py-1 text-xs font-semibold tabular-nums text-brand-700">
                          {ev.awardedMarks} / {ev.maxMarks} marks
                        </span>
                      )}
                      {isTeacher && ev.aiSuggestedMarks !== null && ev.aiSuggestedMarks !== undefined && (
                        <span className="text-[11px] text-ink-muted tabular-nums">
                          Original AI: {ev.aiSuggestedMarks} / {ev.maxMarks}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Side-by-side reference vs student answer */}
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3.5">
                      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
                        Reference Answer
                      </p>
                      <p className="text-sm text-ink-main leading-relaxed">{ev.referenceAnswer}</p>
                    </div>
                    <div className="rounded-md border border-blue-100 bg-brand-50/40 p-3.5">
                      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-brand-700">
                        Student Answer
                      </p>
                      <p className="text-sm text-ink-main leading-relaxed">{ev.studentAnswer}</p>
                    </div>
                  </div>

                  {/* Signal indicators */}
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 pt-1">
                    <MetricBar label="Semantic Similarity" value={ev.semanticSimilarity} />
                    <MetricBar label="Keyword Coverage" value={ev.keywordCoverage} />
                    <MetricBar label="Concept Coverage" value={ev.conceptCoverage} />
                  </div>

                  {/* Rubric breakdown */}
                  {ev.rubricEvaluation && Object.keys(ev.rubricEvaluation).length > 0 && (
                    <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
                      <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
                        Rubric Breakdown
                      </p>
                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                        {Object.entries(ev.rubricEvaluation).map(([crit, val]) => {
                          const awarded =
                            typeof val === 'object' && val !== null
                              ? val.awarded_marks ?? val.marks ?? 0
                              : val;
                          const max =
                            typeof val === 'object' && val !== null
                              ? val.maximum_marks ?? val.max_marks ?? ''
                              : '';
                          return (
                            <div
                              key={crit}
                              className="flex items-center justify-between gap-2 rounded border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                            >
                              <span className="capitalize text-ink-main truncate">{crit}</span>
                              <span className="font-semibold tabular-nums text-navy-900 shrink-0">
                                {awarded}{max !== '' ? ` / ${max}` : ''}
                              </span>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Feedback & keywords */}
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2 border-t border-slate-100 pt-3">
                    <div>
                      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
                        Evaluation Feedback
                      </p>
                      <ul className="space-y-1 text-xs text-ink-main">
                        {(ev.feedback || []).map((msg, fi) => (
                          <li key={fi} className="flex items-start gap-2">
                            <span className="mt-1.5 h-1 w-1 rounded-full bg-brand-600 shrink-0" />
                            <span>{msg}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <div>
                      <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
                        Keyword Evidence
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {(ev.matchedKeywords || []).map((kw) => (
                          <span key={`m-${kw}`} className="rounded border border-green-200 bg-green-50 px-2 py-0.5 text-[11px] font-medium text-green-700">
                            {kw}
                          </span>
                        ))}
                        {(ev.missingKeywords || []).map((kw) => (
                          <span key={`miss-${kw}`} className="rounded border border-red-200 bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-700">
                            Missing: {kw}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>

                  {/* Teacher note */}
                  {isTeacher ? (
                    <div className="pt-1">
                      <label htmlFor={`note-${ev.questionId}`} className="text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
                        Question Comment (optional)
                      </label>
                      <input
                        id={`note-${ev.questionId}`}
                        type="text"
                        value={ev.teacherNote || ''}
                        onChange={(e) => handleNoteChange(idx, e.target.value)}
                        placeholder="Add reasoning for mark adjustment or feedback..."
                        className="form-input mt-1 py-1.5 text-xs"
                      />
                    </div>
                  ) : (
                    ev.teacherNote && (
                      <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-ink-main">
                        <span className="font-semibold text-navy-900">Instructor note: </span>
                        {ev.teacherNote}
                      </div>
                    )
                  )}
                </div>
              ))}

              {/* Teacher final decision panel */}
              {isTeacher ? (
                <>
                  <div className="surface-card p-5 space-y-4">
                    <div>
                      <label htmlFor="overall-comment" className="form-label">
                        Overall Instructor Comment
                      </label>
                      <textarea
                        id="overall-comment"
                        rows={3}
                        value={draftComment}
                        onChange={(e) => setDraftComment(e.target.value)}
                        placeholder="Summary feedback visible to the student once approved..."
                        className="form-input"
                      />
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4">
                      <button
                        type="button"
                        onClick={() => handleAction('review')}
                        disabled={saving || !activeSub.resultId}
                        className="inline-flex items-center gap-1.5 rounded-md border border-amber-300 bg-amber-50 px-3.5 py-2 text-sm font-medium text-amber-800 hover:bg-amber-100 disabled:opacity-60"
                      >
                        <AlertTriangle className="h-4 w-4" />
                        Request Manual Review
                      </button>
                      <div className="flex flex-wrap items-center gap-2">
                        <SecondaryButton onClick={() => handleAction('draft')} disabled={saving || !activeSub.resultId}>
                          <Save className="h-4 w-4" />
                          Save Draft
                        </SecondaryButton>
                        <PrimaryButton onClick={() => handleAction('approve')} disabled={saving || !activeSub.resultId}>
                          <CheckCircle2 className="h-4 w-4" />
                          Approve Marks ({totalAwarded}/{totalMax})
                        </PrimaryButton>
                      </div>
                    </div>
                  </div>

                  {activeSub.auditHistory && activeSub.auditHistory.length > 0 && (
                    <div className="surface-card p-5">
                      <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-ink-muted">
                        Audit History ({activeSub.auditHistory.length})
                      </p>
                      <div className="divide-y divide-slate-100 text-xs">
                        {activeSub.auditHistory.map((entry, ai) => (
                          <div key={ai} className="flex flex-col gap-1 py-2.5 sm:flex-row sm:items-center sm:justify-between">
                            <div>
                              <span className="font-semibold text-navy-900">
                                {entry.action === 'ai_evaluation_completed'
                                  ? 'AI Evaluation Generated'
                                  : 'Teacher Reviewed Result'}
                              </span>
                              <span className="ml-2 text-ink-muted">
                                by {entry.actor_name || entry.actor_role || 'system'}
                              </span>
                              {Array.isArray(entry.mark_changes) && entry.mark_changes.length > 0 && (
                                <p className="mt-0.5 text-[11px] text-ink-muted">
                                  Changes:{' '}
                                  {entry.mark_changes
                                    .map((c) => `${c.question_number}: ${c.previous_marks} → ${c.new_marks}`)
                                    .join(', ')}
                                </p>
                              )}
                            </div>
                            <span className="tabular-nums text-ink-muted shrink-0">
                              {entry.new_total_marks ?? entry.total_marks} m
                              {entry.approval_status ? ` · ${entry.approval_status}` : ''}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              ) : (
                activeSub.teacherComment && (
                  <div className="surface-card p-4">
                    <p className="text-xs font-semibold uppercase tracking-wide text-ink-muted mb-1">
                      Overall Instructor Comment
                    </p>
                    <p className="text-sm text-ink-main">{activeSub.teacherComment}</p>
                  </div>
                )
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
