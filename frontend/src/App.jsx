import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppProvider, useApp } from './context/AppContext';
import { ToastContainer } from './components/common';
import { AppLayout } from './layouts/AppLayout';
import { ProtectedRoute } from './routes/ProtectedRoute';

import { LoginPage } from './pages/auth/LoginPage';
import { RegisterPage } from './pages/auth/RegisterPage';
import { TeacherDashboard } from './pages/teacher/TeacherDashboard';
import { StudentDashboard } from './pages/student/StudentDashboard';
import { ExaminationsPage } from './pages/shared/ExaminationsPage';
import { QuestionManagementPage } from './pages/teacher/QuestionManagementPage';
import { UploadAnswerSheetPage } from './pages/student/UploadAnswerSheetPage';
import { EvaluationPage } from './pages/shared/EvaluationPage';
import { ResultsPage } from './pages/shared/ResultsPage';
import { AnalyticsPage } from './pages/teacher/AnalyticsPage';
import { ProfilePage } from './pages/shared/ProfilePage';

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
