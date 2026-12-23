import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Calendar,
  Clock,
  Edit3,
  Eye,
  Plus,
  Search,
  Trash2,
  Upload,
  Users,
} from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { formatDate } from '../../utils/formatters';
import {
  ConfirmDialog,
  DataTable,
  InputField,
  Modal,
  PageTitle,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
} from '../../components/common';

const EMPTY_FORM = {
  code: '',
  title: '',
  subject: '',
  semester: 'Semester V',
  examDate: '2026-12-30',
  dueDate: '2027-01-04',
  durationMinutes: 60,
  enrolledStudents: 48,
  status: 'upcoming',
  description: '',
};

export function ExaminationsPage() {
  const {
    user,
    examinations,
    examTotalsMap,
    submissions,
    createExamination,
    updateExamination,
    deleteExamination,
  } = useApp();
  const isTeacher = user?.role === 'teacher';
  const [searchParams, setSearchParams] = useSearchParams();

  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [editingExam, setEditingExam] = useState(null);
  const [viewingExam, setViewingExam] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [errors, setErrors] = useState({});

  useEffect(() => {
    if (isTeacher && searchParams.get('new') === '1') {
      openCreate();
      searchParams.delete('new');
      setSearchParams(searchParams, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isTeacher]);

  const openCreate = () => {
    setEditingExam(null);
    setForm(EMPTY_FORM);
    setErrors({});
    setModalOpen(true);
  };

  const openEdit = (exam) => {
    setEditingExam(exam);
    setForm({
      code: exam.code,
      title: exam.title,
      subject: exam.subject,
      semester: exam.semester,
      examDate: exam.examDate,
      dueDate: exam.dueDate || exam.examDate,
      durationMinutes: exam.durationMinutes,
      enrolledStudents: exam.enrolledStudents,
      status: exam.status,
      description: exam.description,
    });
    setErrors({});
    setModalOpen(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    const next = {};
    if (!form.code.trim()) next.code = 'Course code is required.';
    if (!form.title.trim()) next.title = 'Examination title is required.';
    if (!form.subject.trim()) next.subject = 'Subject name is required.';
    if (!form.examDate) next.examDate = 'Exam date is required.';
    if (Number(form.durationMinutes) <= 0) next.durationMinutes = 'Enter a valid duration.';
    setErrors(next);
    if (Object.keys(next).length > 0) return;

    const result = editingExam
      ? await updateExamination(editingExam.id, form)
      : await createExamination(form);
    if (result?.ok) {
      setModalOpen(false);
    }
  };

  const filtered = useMemo(() => {
    return examinations.filter((exam) => {
      const matchesStatus = statusFilter === 'all' || exam.status === statusFilter;
      const q = query.trim().toLowerCase();
      const matchesQuery =
        !q ||
        exam.title.toLowerCase().includes(q) ||
        exam.code.toLowerCase().includes(q) ||
        exam.subject.toLowerCase().includes(q);
      return matchesStatus && matchesQuery;
    });
  }, [examinations, query, statusFilter]);

  const submissionCountsByExam = useMemo(() => {
    const counts = {};
    submissions.forEach((s) => {
      const k = String(s.examId);
      counts[k] = (counts[k] || 0) + 1;
    });
    return counts;
  }, [submissions]);

  const submittedIds = useMemo(
    () =>
      new Set(
        submissions
          .filter((s) => String(s.studentId) === String(user?.id))
          .map((s) => String(s.examId))
      ),
    [submissions, user?.id]
  );

  const columns = [
    {
      key: 'title',
      label: 'Examination',
      render: (exam) => (
        <div className="min-w-[220px]">
          <div className="flex items-center gap-2">
            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold text-navy-900">
              {exam.code}
            </span>
            <p className="font-medium text-navy-900">{exam.title}</p>
          </div>
          <p className="mt-0.5 text-xs text-ink-muted">
            {exam.subject} · {exam.semester}
          </p>
        </div>
      ),
    },
    {
      key: 'examDate',
      label: 'Schedule',
      render: (exam) => (
        <div className="whitespace-nowrap text-xs text-ink-muted">
          <p className="text-sm text-ink-main">{formatDate(exam.examDate)}</p>
          <p>Due {formatDate(exam.dueDate)}</p>
        </div>
      ),
    },
    {
      key: 'marks',
      label: 'Questions / Marks',
      render: (exam) => (
        <div className="whitespace-nowrap text-sm tabular-nums text-ink-main">
          {exam.questions.length} Q · <span className="font-medium">{examTotalsMap[exam.id] || 0} marks</span>
        </div>
      ),
    },
    {
      key: 'status',
      label: 'Status',
      render: (exam) => <StatusBadge status={exam.status} />,
    },
    {
      key: 'actions',
      label: 'Actions',
      cellClassName: 'text-right whitespace-nowrap',
      render: (exam) => (
        <div className="inline-flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setViewingExam(exam)}
            className="btn-ghost px-2 py-1 text-xs"
            title="View details"
          >
            <Eye className="h-3.5 w-3.5" />
            Details
          </button>
          {isTeacher ? (
            <>
              <button
                type="button"
                onClick={() => openEdit(exam)}
                className="btn-ghost px-2 py-1 text-xs"
                title="Edit examination"
              >
                <Edit3 className="h-3.5 w-3.5" />
                Edit
              </button>
              <Link
                to={`/teacher/questions?exam=${exam.id}`}
                className="rounded border border-brand-200 bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-700 hover:bg-brand-100"
              >
                Questions
              </Link>
              <button
                type="button"
                onClick={() => setDeleteTarget(exam)}
                className="btn-ghost px-2 py-1 text-xs text-status-error hover:bg-red-50"
                title="Delete examination"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </>
          ) : exam.status === 'active' && !submittedIds.has(String(exam.id)) ? (
            <Link
              to={`/student/upload?exam=${exam.id}`}
              className="inline-flex items-center gap-1 rounded border border-brand-200 bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-700 hover:bg-brand-100"
            >
              <Upload className="h-3 w-3" />
              Upload
            </Link>
          ) : submittedIds.has(String(exam.id)) ? (
            <StatusBadge status="submitted" />
          ) : null}
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageTitle
        title="Examinations"
        subtitle={
          isTeacher
            ? 'Create, edit, and monitor examination schedules and question totals.'
            : 'Browse active, upcoming, and completed examinations.'
        }
        actions={
          isTeacher && (
            <PrimaryButton onClick={openCreate}>
              <Plus className="h-4 w-4" />
              Create Examination
            </PrimaryButton>
          )
        }
      />

      <div className="surface-card">
        {/* Filters */}
        <div className="flex flex-col gap-3 border-b border-slate-200 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="relative w-full sm:max-w-xs">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search code, title, or subject..."
              className="form-input pl-9"
            />
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {(isTeacher
              ? ['all', 'active', 'upcoming', 'completed', 'draft', 'archived']
              : ['all', 'active', 'upcoming', 'completed']
            ).map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`rounded-md px-3 py-1.5 text-xs font-medium capitalize transition-colors ${
                  statusFilter === st
                    ? 'bg-navy-900 text-white'
                    : 'bg-slate-100 text-ink-muted hover:bg-slate-200 hover:text-navy-900'
                }`}
              >
                {st}
              </button>
            ))}
          </div>
        </div>

        <DataTable
          columns={columns}
          rows={filtered}
          emptyTitle="No matching examinations"
          emptyMessage="Adjust your search filter or create a new examination."
        />
      </div>

      {/* Create / Edit Modal (Teacher) */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingExam ? 'Edit Examination' : 'Create Examination'}
        subtitle="Configure course details, schedule, and status."
        size="lg"
        footer={
          <>
            <SecondaryButton onClick={() => setModalOpen(false)}>Cancel</SecondaryButton>
            <PrimaryButton onClick={handleSave}>
              {editingExam ? 'Save Changes' : 'Create Examination'}
            </PrimaryButton>
          </>
        }
      >
        <form onSubmit={handleSave} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <InputField
            label="Course Code"
            required
            placeholder="e.g. CS306"
            value={form.code}
            onChange={(e) => setForm({ ...form, code: e.target.value })}
            error={errors.code}
          />
          <InputField
            label="Subject"
            required
            placeholder="e.g. Operating Systems"
            value={form.subject}
            onChange={(e) => setForm({ ...form, subject: e.target.value })}
            error={errors.subject}
          />
          <InputField
            label="Examination Title"
            required
            className="sm:col-span-2"
            placeholder="e.g. Operating Systems — Mid Semester Exam"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            error={errors.title}
          />
          <InputField
            label="Semester"
            value={form.semester}
            onChange={(e) => setForm({ ...form, semester: e.target.value })}
          />
          <InputField
            label="Status"
            as="select"
            value={form.status}
            onChange={(e) => setForm({ ...form, status: e.target.value })}
          >
            <option value="draft">Draft</option>
            <option value="upcoming">Upcoming</option>
            <option value="active">Active</option>
            <option value="completed">Completed</option>
            <option value="archived">Archived</option>
          </InputField>
          <InputField
            label="Exam Date"
            type="date"
            required
            value={form.examDate}
            onChange={(e) => setForm({ ...form, examDate: e.target.value })}
            error={errors.examDate}
          />
          <InputField
            label="Submission Due Date"
            type="date"
            value={form.dueDate}
            onChange={(e) => setForm({ ...form, dueDate: e.target.value })}
          />
          <InputField
            label="Duration (minutes)"
            type="number"
            min="15"
            value={form.durationMinutes}
            onChange={(e) => setForm({ ...form, durationMinutes: e.target.value })}
            error={errors.durationMinutes}
          />
          <InputField
            label="Enrolled Students"
            type="number"
            min="1"
            value={form.enrolledStudents}
            onChange={(e) => setForm({ ...form, enrolledStudents: e.target.value })}
          />
          <InputField
            label="Description"
            as="textarea"
            rows={3}
            className="sm:col-span-2"
            placeholder="Topics covered and submission instructions..."
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </form>
      </Modal>

      {/* Details Modal */}
      <Modal
        isOpen={Boolean(viewingExam)}
        onClose={() => setViewingExam(null)}
        title={viewingExam?.title || 'Examination Details'}
        subtitle={viewingExam ? `${viewingExam.code} · ${viewingExam.subject} · ${viewingExam.semester}` : ''}
        size="md"
        footer={
          <>
            <SecondaryButton onClick={() => setViewingExam(null)}>Close</SecondaryButton>
            {isTeacher && viewingExam && (
              <>
                <Link to="/teacher/evaluations">
                  <SecondaryButton>
                    Submissions ({submissionCountsByExam[String(viewingExam.id)] || 0})
                  </SecondaryButton>
                </Link>
                <Link to={`/teacher/questions?exam=${viewingExam.id}`}>
                  <PrimaryButton>Manage Questions</PrimaryButton>
                </Link>
              </>
            )}
          </>
        }
      >
        {viewingExam && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <StatusBadge status={viewingExam.status} />
              <span className="text-sm font-semibold text-navy-900">
                Total Marks: {examTotalsMap[viewingExam.id] || 0}
              </span>
            </div>
            <p className="text-sm text-ink-main leading-relaxed">
              {viewingExam.description || 'No description provided.'}
            </p>
            <div className="grid grid-cols-3 gap-3 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
              <div className="flex items-center gap-2 text-ink-muted">
                <Calendar className="h-4 w-4 text-slate-400" />
                <div>
                  <p className="font-medium text-navy-900">{formatDate(viewingExam.examDate)}</p>
                  <p>Exam Date</p>
                </div>
              </div>
              <div className="flex items-center gap-2 text-ink-muted">
                <Clock className="h-4 w-4 text-slate-400" />
                <div>
                  <p className="font-medium text-navy-900">{viewingExam.durationMinutes} min</p>
                  <p>Duration</p>
                </div>
              </div>
              <div className="flex items-center gap-2 text-ink-muted">
                <Users className="h-4 w-4 text-slate-400" />
                <div>
                  <p className="font-medium text-navy-900">{viewingExam.enrolledStudents}</p>
                  <p>Students</p>
                </div>
              </div>
            </div>
            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-muted">
                Configured Questions ({viewingExam.questions.length})
              </p>
              {viewingExam.questions.length === 0 ? (
                <p className="text-xs text-ink-muted">No questions added yet.</p>
              ) : (
                <div className="space-y-2">
                  {viewingExam.questions.map((q) => (
                    <div
                      key={q.id}
                      className="flex items-start justify-between gap-3 rounded-md border border-slate-200 px-3 py-2 text-sm"
                    >
                      <p className="text-ink-main">
                        <span className="font-semibold text-navy-900 mr-1.5">{q.number}:</span>
                        {q.text}
                      </p>
                      <span className="shrink-0 text-xs font-semibold text-brand-700">
                        {q.maxMarks} m
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>
      <ConfirmDialog
        isOpen={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={async () => {
          if (deleteTarget) {
            await deleteExamination(deleteTarget.id);
          }
          setDeleteTarget(null);
        }}
        title="Delete Examination"
        message={`Delete "${deleteTarget?.title}"? Examinations with existing questions, submissions, or results are protected and should be archived instead.`}
        confirmLabel="Delete Examination"
        destructive
      />
    </div>
  );
}
