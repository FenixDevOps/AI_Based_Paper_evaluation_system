import { useMemo } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { useApp } from '../../context/AppContext';
import {
  ANALYTICS_TREND_DATA,
  MARKS_DISTRIBUTION_DATA,
  SUBJECT_PERFORMANCE_DATA,
} from '../../data/mockData';
import {
  calculatePercentage,
  sumAwardedMarks,
  sumQuestionMarks,
} from '../../utils/formatters';
import { ChartCard, PageTitle } from '../../components/common';

export function AnalyticsPage() {
  const { submissions } = useApp();

  const studentComparison = useMemo(() => {
    const grouped = {};
    submissions.forEach((sub) => {
      const obt = sumAwardedMarks(sub.evaluations);
      const max = sumQuestionMarks(sub.evaluations);
      const pct = calculatePercentage(obt, max);
      if (!grouped[sub.studentName]) {
        grouped[sub.studentName] = { student: sub.studentName.split(' ')[0], totalPct: 0, count: 0 };
      }
      grouped[sub.studentName].totalPct += pct;
      grouped[sub.studentName].count += 1;
    });
    return Object.values(grouped).map((item) => ({
      student: item.student,
      avgPct: Math.round((item.totalPct / item.count) * 10) / 10,
    }));
  }, [submissions]);

  return (
    <div>
      <PageTitle
        title="Performance Analytics"
        subtitle="Class-wide marks distribution, subject comparisons, and examination trends (demonstration data)."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <ChartCard
          title="Marks Distribution"
          subtitle="Number of students per percentage band"
        >
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={MARKS_DISTRIBUTION_DATA} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="range" tick={{ fill: '#64748B', fontSize: 12 }} axisLine={{ stroke: '#E2E8F0' }} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fill: '#64748B', fontSize: 12 }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ borderRadius: '6px', border: '1px solid #E2E8F0', fontSize: '12px' }} />
                <Bar dataKey="count" name="Students" fill="#0B1F3A" radius={[4, 4, 0, 0]} maxBarSize={48} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Examination Comparison"
          subtitle="Average, highest, and lowest percentage scores over recent exams"
        >
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={ANALYTICS_TREND_DATA} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="exam" tick={{ fill: '#64748B', fontSize: 12 }} axisLine={{ stroke: '#E2E8F0' }} tickLine={false} />
                <YAxis domain={[0, 100]} tick={{ fill: '#64748B', fontSize: 12 }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ borderRadius: '6px', border: '1px solid #E2E8F0', fontSize: '12px' }} />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Line type="monotone" dataKey="highest" name="Highest (%)" stroke="#16A34A" strokeWidth={2} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="average" name="Average (%)" stroke="#2563EB" strokeWidth={2.5} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="lowest" name="Lowest (%)" stroke="#D97706" strokeWidth={2} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Subject-Wise Performance"
          subtitle="Average score vs. pass rate percentage"
        >
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={SUBJECT_PERFORMANCE_DATA} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="subject" tick={{ fill: '#64748B', fontSize: 12 }} axisLine={{ stroke: '#E2E8F0' }} tickLine={false} />
                <YAxis domain={[0, 100]} tick={{ fill: '#64748B', fontSize: 12 }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ borderRadius: '6px', border: '1px solid #E2E8F0', fontSize: '12px' }} />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="avgScore" name="Avg Score (%)" fill="#2563EB" radius={[4, 4, 0, 0]} maxBarSize={28} />
                <Bar dataKey="passRate" name="Pass Rate (%)" fill="#16A34A" radius={[4, 4, 0, 0]} maxBarSize={28} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Student Performance Snapshot"
          subtitle="Average score percentage derived from current submission records"
        >
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={studentComparison} layout="vertical" margin={{ top: 8, right: 18, left: 10, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                <XAxis type="number" domain={[0, 100]} tick={{ fill: '#64748B', fontSize: 12 }} axisLine={{ stroke: '#E2E8F0' }} tickLine={false} />
                <YAxis type="category" dataKey="student" tick={{ fill: '#1E293B', fontSize: 12 }} axisLine={false} tickLine={false} width={72} />
                <Tooltip contentStyle={{ borderRadius: '6px', border: '1px solid #E2E8F0', fontSize: '12px' }} />
                <Bar dataKey="avgPct" name="Avg Score (%)" fill="#142D4E" radius={[0, 4, 4, 0]} barSize={26} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>
    </div>
  );
}
