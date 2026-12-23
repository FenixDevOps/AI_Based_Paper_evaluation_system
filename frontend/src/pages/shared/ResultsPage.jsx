import { useMemo, useState } from 'react';
import { Download, Eye } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import {
  calculateGrade,
  calculatePercentage,
  downloadTextFile,
  formatDate,
  sumAwardedMarks,
  sumQuestionMarks,
} from '../../utils/formatters';
import {
  DataTable,
  Modal,
  PageTitle,
  PrimaryButton,
  SecondaryButton,
  StatusBadge,
} from '../../components/common';

export function ResultsPage() {
  const { user, submissions, addToast } = useApp();
  const isTeacher = user?.role === 'teacher';
  const [selected, setSelected] = useState(null);

  const rows = useMemo(() => {
    const base = isTeacher
      ? submissions
      : submissions.filter(
          (s) => String(s.studentId) === String(user?.id) && s.teacherApproved
        );
    return base.map((sub) => {
      const obtained = sumAwardedMarks(sub.evaluations);
      const total = sumQuestionMarks(sub.evaluations);
      const pct = calculatePercentage(obtained, total);
      return {
        ...sub,
        obtained,
        total,
        percentage: pct,
        grade: calculateGrade(pct),
      };
    });
  }, [isTeacher, submissions, user?.id]);

  const downloadSingleResult = (row) => {
    const lines = [
      'GRADELENS — ANSWER SHEET EVALUATION RESULT',
      '==========================================',
      `Student        : ${row.studentName} (${row.rollNumber})`,
      `Examination    : ${row.examTitle}`,
      `Subject        : ${row.subject}`,
      `Submitted Date : ${formatDate(row.submittedAt)}`,
      `Status         : ${row.status}`,
      `Obtained Marks : ${row.obtained} / ${row.total}`,
      `Percentage     : ${row.percentage}%`,
      `Grade          : ${row.grade}`,
      '',
      'QUESTION-WISE BREAKDOWN',
      '-----------------------',
      ...row.evaluations.map(
        (e) =>
          `${e.questionNumber}: ${e.awardedMarks} / ${e.maxMarks} — ${e.questionText}`
      ),
      '',
      `Instructor Comment: ${row.teacherComment || '—'}`,
      '',
      'Note: Generated from GradeLens backend evaluation records.',
    ];
    downloadTextFile(`${row.rollNumber}_${row.subject.replace(/\s+/g, '_')}_result.txt`, lines.join('\n'));
    addToast(`Downloaded result sheet for ${row.studentName}.`);
  };

  const downloadAllCsv = () => {
    const header = 'SubmissionID,StudentName,RollNumber,Examination,Subject,Obtained,Total,Percentage,Grade,Status';
    const csvRows = rows.map(
      (r) =>
        `"${r.id}","${r.studentName}","${r.rollNumber}","${r.examTitle}","${r.subject}",${r.obtained},${r.total},${r.percentage},"${r.grade}","${r.status}"`
    );
    downloadTextFile('gradelens_results_summary.csv', [header, ...csvRows].join('\n'), 'text/csv;charset=utf-8');
    addToast('Results CSV exported.');
  };

  const gradeBadgeClass = (grade) => {
    if (grade === 'A+' || grade === 'A') return 'bg-green-50 text-green-700 border-green-200';
    if (grade === 'B+' || grade === 'B') return 'bg-brand-50 text-brand-700 border-brand-200';
    if (grade === 'C' || grade === 'D') return 'bg-amber-50 text-amber-700 border-amber-200';
    return 'bg-red-50 text-red-700 border-red-200';
  };

  const columns = [
    ...(isTeacher
      ? [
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
        ]
      : []),
    {
      key: 'examTitle',
      label: 'Examination',
      render: (row) => (
        <div className="min-w-[200px]">
          <p className="font-medium text-navy-900">{row.examTitle}</p>
          <p className="text-xs text-ink-muted">{row.subject}</p>
        </div>
      ),
    },
    {
      key: 'marks',
      label: 'Marks',
      render: (row) => (
        <span className="font-semibold tabular-nums text-navy-900">
          {row.obtained} / {row.total}
        </span>
      ),
    },
    {
      key: 'percentage',
      label: 'Percentage',
      render: (row) => <span className="tabular-nums">{row.percentage}%</span>,
    },
    {
      key: 'grade',
      label: 'Grade',
      render: (row) => (
        <span className={`inline-flex rounded border px-2 py-0.5 text-xs font-semibold ${gradeBadgeClass(row.grade)}`}>
          {row.grade}
        </span>
      ),
    },
    {
      key: 'status',
      label: 'Status',
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: 'actions',
      label: 'Actions',
      cellClassName: 'text-right whitespace-nowrap',
      render: (row) => (
        <div className="inline-flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setSelected(row)}
            className="btn-ghost px-2 py-1 text-xs"
          >
            <Eye className="h-3.5 w-3.5" />
            Breakdown
          </button>
          <button
            type="button"
            onClick={() => downloadSingleResult(row)}
            className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-ink-main hover:bg-slate-50 inline-flex items-center gap-1"
          >
            <Download className="h-3.5 w-3.5" />
            Download
          </button>
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageTitle
        title={isTeacher ? 'Results & Grade Ledger' : 'My Results'}
        subtitle="Question-wise marks summary, percentage, grade calculation, and downloadable result reports."
        actions={
          rows.length > 0 && (
            <SecondaryButton onClick={downloadAllCsv}>
              <Download className="h-4 w-4" />
              Export CSV
            </SecondaryButton>
          )
        }
      />

      <div className="surface-card">
        <DataTable
          columns={columns}
          rows={rows}
          emptyTitle="No results available"
          emptyMessage="Results will appear here once answer sheets are evaluated."
        />
      </div>

      {/* Question-wise Result Modal */}
      <Modal
        isOpen={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected ? `${selected.examTitle}` : 'Result Breakdown'}
        subtitle={selected ? `${selected.studentName} (${selected.rollNumber})` : ''}
        size="md"
        footer={
          <>
            <SecondaryButton onClick={() => setSelected(null)}>Close</SecondaryButton>
            {selected && (
              <PrimaryButton onClick={() => downloadSingleResult(selected)}>
                <Download className="h-4 w-4" />
                Download Result
              </PrimaryButton>
            )}
          </>
        }
      >
        {selected && (
          <div className="space-y-4">
            <div className="grid grid-cols-3 gap-3 rounded-md border border-slate-200 bg-slate-50 p-4 text-center">
              <div>
                <p className="text-[11px] font-medium uppercase tracking-wide text-ink-muted">Marks</p>
                <p className="mt-0.5 text-lg font-semibold tabular-nums text-navy-900">
                  {selected.obtained} / {selected.total}
                </p>
              </div>
              <div>
                <p className="text-[11px] font-medium uppercase tracking-wide text-ink-muted">Percentage</p>
                <p className="mt-0.5 text-lg font-semibold tabular-nums text-navy-900">
                  {selected.percentage}%
                </p>
              </div>
              <div>
                <p className="text-[11px] font-medium uppercase tracking-wide text-ink-muted">Grade</p>
                <p className="mt-0.5 text-lg font-semibold text-brand-600">{selected.grade}</p>
              </div>
            </div>

            <div className="divide-y divide-slate-100 rounded-md border border-slate-200">
              {selected.evaluations.map((ev) => (
                <div key={ev.questionId} className="flex items-center justify-between gap-4 px-4 py-3 text-sm">
                  <div className="min-w-0">
                    <span className="font-semibold text-navy-900 mr-1.5">{ev.questionNumber}:</span>
                    <span className="text-ink-main">{ev.questionText}</span>
                  </div>
                  <span className="shrink-0 font-semibold tabular-nums text-navy-900">
                    {ev.awardedMarks} / {ev.maxMarks}
                  </span>
                </div>
              ))}
            </div>

            {selected.teacherComment && (
              <p className="rounded-md border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-ink-main">
                <strong className="text-navy-900">Instructor Comment:</strong> {selected.teacherComment}
              </p>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
