import { lazy, Suspense } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppProvider, useApp } from './context/AppContext';
import { LoadingState, ToastContainer } from './components/common';
import { AppLayout } from './layouts/AppLayout';
import { ProtectedRoute } from './routes/ProtectedRoute';

const LoginPage = lazy(() =>
  import('./pages/auth/LoginPage').then((m) => ({ default: m.LoginPage }))
);
const RegisterPage = lazy(() =>
  import('./pages/auth/RegisterPage').then((m) => ({ default: m.RegisterPage }))
);
const TeacherDashboard = lazy(() =>
  import('./pages/teacher/TeacherDashboard').then((m) => ({ default: m.TeacherDashboard }))
);
const StudentDashboard = lazy(() =>
  import('./pages/student/StudentDashboard').then((m) => ({ default: m.StudentDashboard }))
);
const ExaminationsPage = lazy(() =>
  import('./pages/shared/ExaminationsPage').then((m) => ({ default: m.ExaminationsPage }))
);
const QuestionManagementPage = lazy(() =>
  import('./pages/teacher/QuestionManagementPage').then((m) => ({
    default: m.QuestionManagementPage,
  }))
);
const UploadAnswerSheetPage = lazy(() =>
  import('./pages/student/UploadAnswerSheetPage').then((m) => ({
    default: m.UploadAnswerSheetPage,
  }))
);
const EvaluationPage = lazy(() =>
  import('./pages/shared/EvaluationPage').then((m) => ({ default: m.EvaluationPage }))
);
const ResultsPage = lazy(() =>
  import('./pages/shared/ResultsPage').then((m) => ({ default: m.ResultsPage }))
);
const AnalyticsPage = lazy(() =>
  import('./pages/teacher/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage }))
);
const ProfilePage = lazy(() =>
  import('./pages/shared/ProfilePage').then((m) => ({ default: m.ProfilePage }))
);

function RootRedirect() {
  const { user } = useApp();
  if (!user) return <Navigate to="/login" replace />;
  return (
    <Navigate
      to={user.role === 'teacher' ? '/teacher/dashboard' : '/student/dashboard'}
      replace
    />
  );
}

function AppShell() {
  const { toasts, dismissToast } = useApp();
  return (
    <>
      <Suspense fallback={<LoadingState label="Loading page..." />}>
        <Routes>
        <Route path="/" element={<RootRedirect />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />

        {/* Authenticated Layout */}
        <Route
          element={
            <ProtectedRoute>
              <AppLayout />
            </ProtectedRoute>
          }
        >
          {/* Teacher routes */}
          <Route
            path="/teacher/dashboard"
            element={
              <ProtectedRoute allowedRoles={['teacher']}>
                <TeacherDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/teacher/examinations"
            element={
              <ProtectedRoute allowedRoles={['teacher']}>
                <ExaminationsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/teacher/questions"
            element={
              <ProtectedRoute allowedRoles={['teacher']}>
                <QuestionManagementPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/teacher/evaluations"
            element={
              <ProtectedRoute allowedRoles={['teacher']}>
                <EvaluationPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/teacher/results"
            element={
              <ProtectedRoute allowedRoles={['teacher']}>
                <ResultsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/teacher/analytics"
            element={
              <ProtectedRoute allowedRoles={['teacher']}>
                <AnalyticsPage />
              </ProtectedRoute>
            }
          />

          {/* Student routes */}
          <Route
            path="/student/dashboard"
            element={
              <ProtectedRoute allowedRoles={['student']}>
                <StudentDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/examinations"
            element={
              <ProtectedRoute allowedRoles={['student']}>
                <ExaminationsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/upload"
            element={
              <ProtectedRoute allowedRoles={['student']}>
                <UploadAnswerSheetPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/evaluations"
            element={
              <ProtectedRoute allowedRoles={['student']}>
                <EvaluationPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/results"
            element={
              <ProtectedRoute allowedRoles={['student']}>
                <ResultsPage />
              </ProtectedRoute>
            }
          />

          {/* Shared route */}
          <Route path="/profile" element={<ProfilePage />} />
        </Route>

        <Route path="*" element={<RootRedirect />} />
        </Routes>
      </Suspense>

      <ToastContainer toasts={toasts} onDismiss={dismissToast} />
    </>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppProvider>
        <AppShell />
      </AppProvider>
    </BrowserRouter>
  );
}
