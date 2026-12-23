import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  Edit3,
  Plus,
  Trash2,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { sumQuestionMarks } from '../../utils/formatters';
import {
  ConfirmDialog,
  EmptyState,
  InputField,
  Modal,
  PageTitle,
  PrimaryButton,
  SecondaryButton,
} from '../../components/common';

const EMPTY_QUESTION = {
  number: '',
  text: '',
  maxMarks: 10,
  referenceAnswer: '',
  keywordsText: '',
  rubric: [
    { criterion: 'Definition', maxMarks: 2 },
    { criterion: 'Explanation', maxMarks: 5 },
    { criterion: 'Example', maxMarks: 3 },
  ],
};

export function QuestionManagementPage() {
  const { examinations, addQuestion, updateQuestion, deleteQuestion } = useApp();
  const [searchParams] = useSearchParams();
  const initialExamId = searchParams.get('exam') || examinations[0]?.id || '';

  const [selectedExamId, setSelectedExamId] = useState(initialExamId);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingQ, setEditingQ] = useState(null);
  const [form, setForm] = useState(EMPTY_QUESTION);
  const [errors, setErrors] = useState({});
  const [deleteTarget, setDeleteTarget] = useState(null);

  const selectedExam =
    examinations.find((e) => String(e.id) === String(selectedExamId)) || examinations[0];
  const totalExamMarks = selectedExam ? sumQuestionMarks(selectedExam.questions) : 0;

  const openAdd = () => {
    const nextNum = selectedExam ? `Q${selectedExam.questions.length + 1}` : 'Q1';
    setEditingQ(null);
    setForm({ ...EMPTY_QUESTION, number: nextNum, rubric: [{ criterion: 'Definition', maxMarks: 2 }, { criterion: 'Explanation', maxMarks: 5 }, { criterion: 'Example', maxMarks: 3 }] });
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (q) => {
    setEditingQ(q);
    setForm({
      number: q.number,
      text: q.text,
      maxMarks: q.maxMarks,
      referenceAnswer: q.referenceAnswer,
      keywordsText: (q.keywords || []).join(', '),
      rubric:
        q.rubric && q.rubric.length > 0
          ? q.rubric.map((r) => ({ ...r }))
          : [{ criterion: 'Overall Answer', maxMarks: q.maxMarks }],
    });
    setErrors({});
    setModalOpen(true);
  };

  const updateRubricRow = (idx, field, val) => {
    setForm((prev) => ({
      ...prev,
      rubric: prev.rubric.map((row, i) => (i === idx ? { ...row, [field]: val } : row)),
    }));
  };

  const addRubricRow = () => {
    setForm((prev) => ({
      ...prev,
      rubric: [...prev.rubric, { criterion: '', maxMarks: 1 }],
    }));
  };

  const removeRubricRow = (idx) => {
    setForm((prev) => ({
      ...prev,
      rubric: prev.rubric.filter((_, i) => i !== idx),
    }));
  };

  const rubricSum = form.rubric.reduce((acc, r) => acc + (Number(r.maxMarks) || 0), 0);
  const rubricMismatch = Math.abs(rubricSum - Number(form.maxMarks || 0)) > 0.01;

  const handleSave = async (e) => {
    e.preventDefault();
    const next = {};
    if (!form.number.trim()) next.number = 'Question number is required.';
    if (!form.text.trim()) next.text = 'Question description is required.';
    if (!form.maxMarks || Number(form.maxMarks) <= 0) next.maxMarks = 'Enter positive marks.';
    if (!form.referenceAnswer.trim()) next.referenceAnswer = 'Reference answer is required.';
    if (form.rubric.length === 0 || form.rubric.some((r) => !r.criterion.trim() || Number(r.maxMarks) <= 0)) {
      next.rubric = 'All rubric criteria require a name and positive marks.';
    } else if (rubricMismatch) {
      next.rubric = `Rubric criteria sum (${rubricSum}) must equal question maximum marks (${form.maxMarks}).`;
    }
    setErrors(next);
    if (Object.keys(next).length > 0 || !selectedExam) return;

    const payload = {
      number: form.number.trim(),
      text: form.text.trim(),
      maxMarks: Number(form.maxMarks),
      referenceAnswer: form.referenceAnswer.trim(),
      keywords: form.keywordsText
        .split(',')
        .map((k) => k.trim())
        .filter(Boolean),
      rubric: form.rubric.map((r) => ({
        criterion: r.criterion.trim(),
        maxMarks: Number(r.maxMarks),
      })),
    };

    const result = editingQ
      ? await updateQuestion(selectedExam.id, editingQ.id, payload)
      : await addQuestion(selectedExam.id, payload);
    if (result?.ok) {
      setModalOpen(false);
    }
  };

  return (
    <div>
      <PageTitle
        title="Question Management"
        subtitle="Configure questions, reference answers, keywords, and marking rubrics with automatic total marks calculation."
        actions={
          selectedExam && (
            <PrimaryButton onClick={openAdd}>
              <Plus className="h-4 w-4" />
              Add Question
            </PrimaryButton>
          )
        }
      />

      {/* Exam selector + live auto-total bar */}
      <div className="surface-card mb-6 p-4 sm:p-5 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="w-full md:max-w-md">
          <label htmlFor="select-exam" className="form-label">
            Select Examination
          </label>
          <select
            id="select-exam"
            value={selectedExam?.id || ''}
            onChange={(e) => setSelectedExamId(e.target.value)}
            className="form-input"
          >
            {examinations.map((exam) => (
              <option key={exam.id} value={exam.id}>
                {exam.code} — {exam.title}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-center gap-6 border-t border-slate-200 pt-3 md:border-t-0 md:pt-0 md:border-l md:pl-6">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
              Questions
            </p>
            <p className="text-xl font-semibold tabular-nums text-navy-900">
              {selectedExam?.questions.length || 0}
            </p>
          </div>
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
              Calculated Total Marks
            </p>
            <p className="text-xl font-semibold tabular-nums text-brand-600">
              {totalExamMarks}
            </p>
          </div>
        </div>
      </div>

      {/* Question List */}
      {!selectedExam || selectedExam.questions.length === 0 ? (
        <EmptyState
          title="No questions configured"
          message="Add questions with reference answers and rubrics to enable structured evaluation."
          action={
            selectedExam && (
              <PrimaryButton onClick={openAdd}>
                <Plus className="h-4 w-4" />
                Add First Question
              </PrimaryButton>
            )
          }
        />
      ) : (
        <div className="space-y-4">
          {selectedExam.questions.map((q) => (
            <div key={q.id} className="surface-card p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-navy-900 px-2 py-0.5 text-xs font-semibold text-white">
                      {q.number}
                    </span>
                    <span className="rounded bg-brand-50 border border-brand-200 px-2 py-0.5 text-xs font-semibold text-brand-700">
                      {q.maxMarks} marks
                    </span>
                  </div>
                  <h3 className="mt-2 text-sm font-semibold text-navy-900">{q.text}</h3>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <SecondaryButton className="px-2.5 py-1.5 text-xs" onClick={() => openEdit(q)}>
                    <Edit3 className="h-3.5 w-3.5" />
                    Edit
                  </SecondaryButton>
                  <button
                    type="button"
                    onClick={() => setDeleteTarget(q)}
                    className="inline-flex items-center gap-1 rounded-md border border-red-200 bg-white px-2.5 py-1.5 text-xs font-medium text-status-error hover:bg-red-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete
                  </button>
                </div>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3 border-t border-slate-100 pt-4">
                <div className="lg:col-span-2">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-muted mb-1">
                    Reference Answer
                  </p>
                  <p className="text-sm text-ink-main leading-relaxed">{q.referenceAnswer}</p>
                  {q.keywords && q.keywords.length > 0 && (
                    <div className="mt-3 flex flex-wrap items-center gap-1.5">
                      <span className="text-[11px] font-medium text-ink-muted mr-1">Keywords:</span>
                      {q.keywords.map((kw) => (
                        <span
                          key={kw}
                          className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-700"
                        >
                          {kw}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-muted mb-2">
                    Evaluation Rubric
                  </p>
                  <div className="space-y-1.5 text-xs">
                    {(q.rubric || []).map((r, i) => (
                      <div key={`${r.criterion}-${i}`} className="flex items-center justify-between">
                        <span className="text-ink-main">{r.criterion}</span>
                        <span className="font-semibold tabular-nums text-navy-900">{r.maxMarks} m</span>
                      </div>
                    ))}
                    <div className="mt-2 flex items-center justify-between border-t border-slate-200 pt-1.5 font-semibold text-navy-900">
                      <span>Total</span>
                      <span className="tabular-nums">{q.maxMarks} m</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Add / Edit Question Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingQ ? `Edit Question ${editingQ.number}` : 'Add Question'}
        subtitle="Ensure the sum of rubric criterion marks equals maximum marks."
        size="lg"
        footer={
          <>
            <SecondaryButton onClick={() => setModalOpen(false)}>Cancel</SecondaryButton>
            <PrimaryButton onClick={handleSave}>
              {editingQ ? 'Save Question' : 'Add Question'}
            </PrimaryButton>
          </>
        }
      >
        <form onSubmit={handleSave} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <InputField
              label="Question Number"
              required
              placeholder="e.g. Q3"
              value={form.number}
              onChange={(e) => setForm({ ...form, number: e.target.value })}
              error={errors.number}
            />
            <InputField
              label="Maximum Marks"
              type="number"
              min="0.5"
              step="0.5"
              required
              value={form.maxMarks}
              onChange={(e) => setForm({ ...form, maxMarks: e.target.value })}
              error={errors.maxMarks}
            />
            <InputField
              label="Target Keywords"
              placeholder="comma-separated"
              value={form.keywordsText}
              onChange={(e) => setForm({ ...form, keywordsText: e.target.value })}
              helper="Optional key concepts"
            />
          </div>

          <InputField
            label="Question Description"
            as="textarea"
            rows={2}
            required
            placeholder="Write the exam question prompt..."
            value={form.text}
            onChange={(e) => setForm({ ...form, text: e.target.value })}
            error={errors.text}
          />

          <InputField
            label="Reference Answer"
            as="textarea"
            rows={4}
            required
            placeholder="Ideal teacher-provided reference answer used by the AI evaluation engine..."
            value={form.referenceAnswer}
            onChange={(e) => setForm({ ...form, referenceAnswer: e.target.value })}
            error={errors.referenceAnswer}
          />

          {/* Rubric Builder */}
          <div className="rounded-md border border-slate-200 bg-slate-50/60 p-4">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-navy-900">
                  Evaluation Rubric
                </p>
                <p
                  className={`text-xs font-medium ${
                    rubricMismatch ? 'text-status-error' : 'text-status-success'
                  }`}
                >
                  Criteria sum: {rubricSum} / {form.maxMarks || 0} marks
                </p>
              </div>
              <button
                type="button"
                onClick={addRubricRow}
                className="text-xs font-medium text-brand-600 hover:text-brand-700 inline-flex items-center gap-1"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Criterion
              </button>
            </div>

            <div className="space-y-2">
              {form.rubric.map((row, idx) => (
                <div key={idx} className="flex items-center gap-2">
                  <input
                    type="text"
                    placeholder="Criterion name (e.g. Definition)"
                    value={row.criterion}
                    onChange={(e) => updateRubricRow(idx, 'criterion', e.target.value)}
                    className="form-input flex-1"
                  />
                  <input
                    type="number"
                    min="0.5"
                    step="0.5"
                    value={row.maxMarks}
                    onChange={(e) => updateRubricRow(idx, 'maxMarks', e.target.value)}
                    className="form-input w-24 tabular-nums"
                    aria-label="Criterion marks"
                  />
                  {form.rubric.length > 1 && (
                    <button
                      type="button"
                      onClick={() => removeRubricRow(idx)}
                      className="rounded p-2 text-slate-400 hover:bg-red-50 hover:text-status-error"
                      aria-label="Remove criterion"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              ))}
            </div>

            {errors.rubric && (
              <p className="mt-2 flex items-center gap-1 text-xs text-status-error">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                <span>{errors.rubric}</span>
              </p>
            )}
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        isOpen={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={async () => {
          if (selectedExam && deleteTarget) {
            await deleteQuestion(selectedExam.id, deleteTarget.id);
          }
          setDeleteTarget(null);
        }}
        title="Delete Question"
        message={`Are you sure you want to delete ${deleteTarget?.number} ("${deleteTarget?.text?.slice(0, 60)}...")? Total examination marks will recalculate automatically.`}
        confirmLabel="Delete Question"
        destructive
      />
    </div>
  );
}
