import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Calendar,
  CheckCircle2,
  Clock,
  FileText,
  Upload,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useApp } from '../../context/AppContext';
import {
  calculateGrade,
  calculatePercentage,
  formatDate,
  sumAwardedMarks,
  sumQuestionMarks,
} from '../../utils/formatters';
import {
  ChartCard,
  PrimaryButton,
  StatusBadge,
} from '../../components/common';

export function StudentDashboard() {
  const { user, examinations, submissions, examTotalsMap } = useApp();

  // Match student's own submissions (or fallback to Aarav's demo history for newly registered demos)
  const studentSubs = submissions.filter((s) => s.studentId === user?.id);
  const mySubmissions = studentSubs;

  const submittedExamIds = new Set(mySubmissions.map((s) => s.examId));
  const availableExams = examinations.filter((e) => e.status === 'active');
  const upcomingExams = examinations.filter((e) => e.status === 'upcoming');
  const pendingSubs = mySubmissions.filter(
    (s) => s.status === 'pending' || s.status === 'needs_review'
  );
  const evaluatedSubs = mySubmissions.filter((s) => s.status === 'evaluated');

  const chartData = evaluatedSubs.map((sub) => {
    const obtained = sumAwardedMarks(sub.evaluations);
    const total = sumQuestionMarks(sub.evaluations);
    return {
      exam: sub.subject,
      percentage: calculatePercentage(obtained, total),
    };
  });

  const avgPercent =
    chartData.length > 0
      ? Math.round((chartData.reduce((a, b) => a + b.percentage, 0) / chartData.length) * 10) / 10
      : null;

  return (
    <div className="space-y-6">
      {/* Student Welcome Banner (distinct from teacher KPI grid) */}
      <div className="surface-card bg-navy-900 text-white p-5 sm:p-6 border-navy-900">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-xs font-medium uppercase tracking-wider text-brand-200">
              {user?.rollNumber || 'Student Account'} · {user?.institution || 'CSE Department'}
            </p>
            <h1 className="mt-1 text-xl font-semibold text-white">
              Welcome back, {user?.name || 'Student'}
            </h1>
            <p className="mt-1 text-sm text-slate-300">
              {availableExams.length} open examination(s) available · {pendingSubs.length} evaluation(s) in progress.
            </p>
          </div>
          <Link to="/student/upload" className="shrink-0">
            <PrimaryButton className="bg-brand-600 hover:bg-brand-500">
              <Upload className="h-4 w-4" />
              Upload Answer Sheet
            </PrimaryButton>
          </Link>
        </div>
      </div>

      {/* Asymmetric Student Workspace */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left column (7/12): Examination Schedule & Submission Status */}
        <div className="lg:col-span-7 space-y-6">
          <div className="surface-card">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
              <div>
                <h2 className="text-sm font-semibold text-navy-900">Available Examinations</h2>
                <p className="text-xs text-ink-muted">Open for answer sheet submission</p>
              </div>
              <Link to="/student/examinations" className="text-xs font-medium text-brand-600 hover:text-brand-700">
                Browse all
              </Link>
            </div>
            <div className="divide-y divide-slate-100">
              {availableExams.length === 0 ? (
                <p className="px-5 py-8 text-center text-sm text-ink-muted">
                  No open examinations right now.
                </p>
              ) : (
                availableExams.map((exam) => {
                  const hasSubmitted = submittedExamIds.has(exam.id);
                  return (
                    <div key={exam.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="rounded bg-brand-50 px-1.5 py-0.5 text-[11px] font-semibold text-brand-700">
                            {exam.code}
                          </span>
                          <p className="text-sm font-semibold text-navy-900">{exam.title}</p>
                        </div>
                        <p className="mt-1 flex items-center gap-3 text-xs text-ink-muted">
                          <span className="inline-flex items-center gap-1">
                            <Calendar className="h-3.5 w-3.5" />
                            Due {formatDate(exam.dueDate)}
                          </span>
                          <span>{examTotalsMap[exam.id] || 0} marks</span>
                        </p>
                      </div>
                      {hasSubmitted ? (
                        <StatusBadge status="submitted" />
                      ) : (
                        <Link
                          to={`/student/upload?exam=${exam.id}`}
                          className="inline-flex items-center gap-1.5 rounded-md border border-brand-200 bg-brand-50 px-3 py-1.5 text-xs font-medium text-brand-700 hover:bg-brand-100 whitespace-nowrap"
                        >
                          <Upload className="h-3.5 w-3.5" />
                          Submit Sheet
                        </Link>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          <div className="surface-card">
            <div className="border-b border-slate-200 px-5 py-4">
              <h2 className="text-sm font-semibold text-navy-900">Upcoming Examinations</h2>
              <p className="text-xs text-ink-muted">Prepare ahead for scheduled assessments</p>
            </div>
            <div className="divide-y divide-slate-100">
              {upcomingExams.length === 0 ? (
                <p className="px-5 py-6 text-center text-sm text-ink-muted">
                  No upcoming examinations scheduled.
                </p>
              ) : (
                upcomingExams.map((exam) => (
                  <div key={exam.id} className="flex items-center justify-between gap-3 px-5 py-3.5">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-navy-900">{exam.title}</p>
                      <p className="mt-0.5 text-xs text-ink-muted">
                        {formatDate(exam.examDate)} · {exam.durationMinutes} mins · {examTotalsMap[exam.id] || 0} marks
                      </p>
                    </div>
                    <StatusBadge status="upcoming" />
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        {/* Right column (5/12): Compact Status Strip + Performance + Recent Results */}
        <div className="lg:col-span-5 space-y-6">
          <div className="surface-card grid grid-cols-3 divide-x divide-slate-200 text-center">
            <div className="p-4">
              <FileText className="mx-auto mb-1 h-4 w-4 text-brand-600" />
              <p className="text-xl font-semibold tabular-nums text-navy-900">{mySubmissions.length}</p>
              <p className="text-[11px] font-medium text-ink-muted">Submitted</p>
            </div>
            <div className="p-4">
              <Clock className="mx-auto mb-1 h-4 w-4 text-status-warning" />
              <p className="text-xl font-semibold tabular-nums text-navy-900">{pendingSubs.length}</p>
              <p className="text-[11px] font-medium text-ink-muted">Pending</p>
            </div>
            <div className="p-4">
              <CheckCircle2 className="mx-auto mb-1 h-4 w-4 text-status-success" />
              <p className="text-xl font-semibold tabular-nums text-navy-900">{evaluatedSubs.length}</p>
              <p className="text-[11px] font-medium text-ink-muted">Evaluated</p>
            </div>
          </div>

          <ChartCard
            title="Performance Overview"
            subtitle={avgPercent !== null ? `Average across evaluated exams: ${avgPercent}%` : 'No evaluated exams yet'}
          >
            {chartData.length > 0 ? (
              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                    <defs>
                      <linearGradient id="scoreFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#2563EB" stopOpacity={0.18} />
                        <stop offset="95%" stopColor="#2563EB" stopOpacity={0.01} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis dataKey="exam" tick={{ fill: '#64748B', fontSize: 11 }} axisLine={{ stroke: '#E2E8F0' }} tickLine={false} />
                    <YAxis domain={[0, 100]} tick={{ fill: '#64748B', fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ borderRadius: '6px', border: '1px solid #E2E8F0', fontSize: '12px' }} />
                    <Area
                      type="monotone"
                      dataKey="percentage"
                      name="Score (%)"
                      stroke="#2563EB"
                      strokeWidth={2}
                      fill="url(#scoreFill)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="py-10 text-center text-xs text-ink-muted">
                Upload and receive evaluated marks to view your score trend.
              </p>
            )}
          </ChartCard>

          <div className="surface-card">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <h2 className="text-sm font-semibold text-navy-900">Recent Results</h2>
              <Link to="/student/results" className="text-xs font-medium text-brand-600 hover:text-brand-700">
                All results
              </Link>
            </div>
            <div className="divide-y divide-slate-100">
              {evaluatedSubs.length === 0 ? (
                <p className="px-5 py-6 text-center text-xs text-ink-muted">
                  No published results yet.
                </p>
              ) : (
                evaluatedSubs.slice(0, 3).map((sub) => {
                  const obtained = sumAwardedMarks(sub.evaluations);
                  const total = sumQuestionMarks(sub.evaluations);
                  const pct = calculatePercentage(obtained, total);
                  const grade = calculateGrade(pct);
                  return (
                    <div key={sub.id} className="flex items-center justify-between gap-3 px-5 py-3.5">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-navy-900">{sub.subject}</p>
                        <p className="text-xs text-ink-muted">
                          {obtained} / {total} ({pct}%)
                        </p>
                      </div>
                      <div className="flex items-center gap-3 shrink-0">
                        <span className="rounded bg-green-50 border border-green-200 px-2 py-0.5 text-xs font-semibold text-green-700">
                          {grade}
                        </span>
                        <Link
                          to={`/student/evaluations?submission=${sub.id}`}
                          className="text-xs font-medium text-brand-600 hover:text-brand-700 inline-flex items-center gap-0.5"
                        >
                          Feedback
                          <ArrowRight className="h-3 w-3" />
                        </Link>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
