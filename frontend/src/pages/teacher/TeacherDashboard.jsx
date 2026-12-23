import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ClipboardList,
  Clock,
  Plus,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useApp } from '../../context/AppContext';
import {
  formatDate,
  sumAwardedMarks,
  sumQuestionMarks,
} from '../../utils/formatters';
import {
  ChartCard,
  DataTable,
  PageTitle,
  PrimaryButton,
  SecondaryButton,
  StatCard,
  StatusBadge,
} from '../../components/common';

export function TeacherDashboard() {
  const { user, examinations, submissions, analytics, examTotalsMap } = useApp();
  const subjectPerformance = analytics?.subject_performance || [];

  const totalStudents = Math.max(
    0,
    ...examinations.map((e) => e.enrolledStudents || 0),
    new Set(submissions.map((s) => s.studentId)).size
  );
  const pendingCount = submissions.filter(
    (s) => s.status === 'pending' || s.status === 'needs_review'
  ).length;
  const completedCount = submissions.filter((s) => s.status === 'evaluated').length;
  const flaggedSubmissions = submissions.filter((s) => s.requiresManualReview);

  const submissionColumns = [
    {
      key: 'studentName',
      label: 'Student',
      render: (row) => (
        <div>
          <p className="font-medium text-navy-900">{row.studentName}</p>
          <p className="text-xs text-ink-muted">{row.rollNumber}</p>
        </div>
      ),
    },
    {
      key: 'examTitle',
      label: 'Examination',
      render: (row) => (
        <div className="max-w-[220px]">
          <p className="truncate text-ink-main">{row.subject}</p>
          <p className="truncate text-xs text-ink-muted">{formatDate(row.submittedAt)}</p>
        </div>
      ),
    },
    {
      key: 'score',
      label: 'Marks',
      render: (row) => {
        const obtained = sumAwardedMarks(row.evaluations);
        const max = sumQuestionMarks(row.evaluations);
        return (
          <span className="font-medium tabular-nums text-navy-900">
            {obtained} / {max}
          </span>
        );
      },
    },
    {
      key: 'status',
      label: 'Status',
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: 'action',
      label: '',
      cellClassName: 'text-right whitespace-nowrap',
      render: (row) => (
        <Link
          to={`/teacher/evaluations?submission=${row.id}`}
          className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:text-brand-700"
        >
          Review
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      ),
    },
  ];

  return (
    <div>
      <PageTitle
        title={`Good day, ${user?.name?.split(' ')[0] || 'Instructor'}`}
        subtitle="Overview of active examinations, incoming submissions, and evaluations needing attention."
        actions={
          <>
            <Link to="/teacher/questions">
              <SecondaryButton>Manage Questions</SecondaryButton>
            </Link>
            <Link to="/teacher/examinations?new=1">
              <PrimaryButton>
                <Plus className="h-4 w-4" />
                New Examination
              </PrimaryButton>
            </Link>
          </>
        }
      />

      {/* Core KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4 mb-6">
        <StatCard
          label="Total Examinations"
          value={examinations.length}
          helper={`${examinations.filter((e) => e.status === 'active').length} currently active`}
          icon={BookOpen}
          tone="navy"
        />
        <StatCard
          label="Total Students"
          value={totalStudents}
          helper="Enrolled across Semester V"
          icon={Users}
          tone="blue"
        />
        <StatCard
          label="Pending Evaluations"
          value={pendingCount}
          helper={`${flaggedSubmissions.length} flagged for manual review`}
          icon={Clock}
          tone="warning"
        />
        <StatCard
          label="Completed Evaluations"
          value={completedCount}
          helper="Approved and ready for students"
          icon={CheckCircle2}
          tone="success"
        />
      </div>

      {/* Main asymmetric workspace */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3 mb-6">
        {/* Left: Recent Submissions */}
        <div className="surface-card xl:col-span-2 flex flex-col">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <div>
              <h2 className="text-sm font-semibold text-navy-900">Recent Submissions</h2>
              <p className="text-xs text-ink-muted">
                Latest uploaded answer sheets awaiting verification or approval
              </p>
            </div>
            <Link
              to="/teacher/evaluations"
              className="text-xs font-medium text-brand-600 hover:text-brand-700 whitespace-nowrap"
            >
              View all
            </Link>
          </div>
          <DataTable
            columns={submissionColumns}
            rows={submissions.slice(0, 5)}
            emptyTitle="No submissions yet"
            emptyMessage="Student answer sheets will appear here once uploaded."
          />
        </div>

        {/* Right: Attention & Quick Actions */}
        <div className="space-y-5">
          {flaggedSubmissions.length > 0 && (
            <div className="surface-card border-amber-200 bg-amber-50/40 p-4">
              <div className="flex items-center gap-2 mb-2.5">
                <AlertTriangle className="h-4 w-4 text-status-warning" />
                <h3 className="text-sm font-semibold text-navy-900">
                  Needs Manual Review ({flaggedSubmissions.length})
                </h3>
              </div>
              <div className="space-y-2.5">
                {flaggedSubmissions.slice(0, 3).map((sub) => (
                  <Link
                    key={sub.id}
                    to={`/teacher/evaluations?submission=${sub.id}`}
                    className="block rounded-md border border-amber-200/80 bg-white px-3 py-2.5 hover:border-brand-400"
                  >
                    <p className="text-xs font-semibold text-navy-900">{sub.studentName}</p>
                    <p className="mt-0.5 text-xs text-ink-muted">
                      {sub.subject} · OCR {Math.round((sub.ocrConfidence || 0) * 100)}%
                    </p>
                  </Link>
                ))}
              </div>
            </div>
          )}

          <div className="surface-card p-4">
            <h3 className="text-sm font-semibold text-navy-900 mb-3">Quick Actions</h3>
            <div className="space-y-2">
              {[
                { label: 'Create a new examination', to: '/teacher/examinations?new=1', icon: Plus },
                { label: 'Add questions & rubrics', to: '/teacher/questions', icon: ClipboardList },
                { label: 'Review flagged evaluations', to: '/teacher/evaluations?filter=needs_review', icon: AlertTriangle },
                { label: 'View full results & export', to: '/teacher/results', icon: CheckCircle2 },
              ].map(({ label, to, icon: Icon }) => (
                <Link
                  key={label}
                  to={to}
                  className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-2.5 text-sm font-medium text-ink-main hover:bg-brand-50 hover:border-brand-200 hover:text-brand-700"
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4 text-slate-500" />
                    {label}
                  </span>
                  <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
                </Link>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Bottom: Subject Analytics + Recent Examinations */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <ChartCard
          title="Subject-Wise Average Performance"
          subtitle="Mean score percentage across evaluated submissions"
          action={
            <Link to="/teacher/analytics" className="text-xs font-medium text-brand-600 hover:text-brand-700">
              Full analytics
            </Link>
          }
        >
          {subjectPerformance.length === 0 ? (
            <p className="py-20 text-center text-xs text-ink-muted">
              Evaluated submissions will appear here once graded.
            </p>
          ) : (
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={subjectPerformance} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="subject" tick={{ fill: '#64748B', fontSize: 12 }} axisLine={{ stroke: '#E2E8F0' }} tickLine={false} />
                <YAxis domain={[0, 100]} tick={{ fill: '#64748B', fontSize: 12 }} axisLine={false} tickLine={false} />
                <Tooltip
                  cursor={{ fill: '#EFF6FF' }}
                  contentStyle={{
                    borderRadius: '6px',
                    border: '1px solid #E2E8F0',
                    fontSize: '12px',
                  }}
                />
                <Bar dataKey="avgScore" name="Avg Score (%)" fill="#2563EB" radius={[4, 4, 0, 0]} maxBarSize={42} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          )}
        </ChartCard>

        <div className="surface-card flex flex-col">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <div>
              <h3 className="text-sm font-semibold text-navy-900">Recent Examinations</h3>
              <p className="text-xs text-ink-muted">Configured questions and total marks</p>
            </div>
            <Link to="/teacher/examinations" className="text-xs font-medium text-brand-600 hover:text-brand-700">
              All exams
            </Link>
          </div>
          <div className="divide-y divide-slate-100">
            {examinations.slice(0, 4).map((exam) => (
              <div key={exam.id} className="flex items-center justify-between gap-3 px-5 py-3.5 hover:bg-slate-50/70">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold text-navy-900">
                      {exam.code}
                    </span>
                    <p className="truncate text-sm font-medium text-navy-900">{exam.title}</p>
                  </div>
                  <p className="mt-0.5 text-xs text-ink-muted">
                    {exam.questions.length} question(s) · {examTotalsMap[exam.id] || 0} marks · {formatDate(exam.examDate)}
                  </p>
                </div>
                <StatusBadge status={exam.status} />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
