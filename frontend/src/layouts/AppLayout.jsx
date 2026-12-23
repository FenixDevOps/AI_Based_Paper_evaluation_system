import { useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { Sidebar } from '../components/layout/Sidebar';
import { Header } from '../components/layout/Header';
import { useApp } from '../context/AppContext';

const ROUTE_META = {
  '/teacher/dashboard': { title: 'Teacher Dashboard', breadcrumbs: [{ label: 'Teacher' }, { label: 'Dashboard' }] },
  '/teacher/examinations': { title: 'Examinations', breadcrumbs: [{ label: 'Teacher', to: '/teacher/dashboard' }, { label: 'Examinations' }] },
  '/teacher/questions': { title: 'Question Management', breadcrumbs: [{ label: 'Teacher', to: '/teacher/dashboard' }, { label: 'Question Bank' }] },
  '/teacher/evaluations': { title: 'AI Evaluation Review', breadcrumbs: [{ label: 'Teacher', to: '/teacher/dashboard' }, { label: 'Evaluations' }] },
  '/teacher/results': { title: 'Results & Grades', breadcrumbs: [{ label: 'Teacher', to: '/teacher/dashboard' }, { label: 'Results' }] },
  '/teacher/analytics': { title: 'Performance Analytics', breadcrumbs: [{ label: 'Teacher', to: '/teacher/dashboard' }, { label: 'Analytics' }] },
  '/student/dashboard': { title: 'Student Dashboard', breadcrumbs: [{ label: 'Student' }, { label: 'Dashboard' }] },
  '/student/examinations': { title: 'Examinations', breadcrumbs: [{ label: 'Student', to: '/student/dashboard' }, { label: 'Examinations' }] },
  '/student/upload': { title: 'Upload Answer Sheet', breadcrumbs: [{ label: 'Student', to: '/student/dashboard' }, { label: 'Upload' }] },
  '/student/evaluations': { title: 'My Evaluations', breadcrumbs: [{ label: 'Student', to: '/student/dashboard' }, { label: 'Evaluations' }] },
  '/student/results': { title: 'My Results', breadcrumbs: [{ label: 'Student', to: '/student/dashboard' }, { label: 'Results' }] },
  '/profile': { title: 'Account Profile', breadcrumbs: [{ label: 'Account' }, { label: 'Profile' }] },
};

export function AppLayout() {
  const { user, apiConnected, notifications, markAllNotificationsRead, logout } = useApp();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  const meta = ROUTE_META[location.pathname] || {
    title: 'GradeLens',
    breadcrumbs: [],
  };

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] flex">
      <Sidebar
        role={user?.role || 'student'}
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((c) => !c)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        onLogout={handleLogout}
      />

      <div
        className={`flex flex-1 flex-col min-w-0 transition-[padding-left] duration-200 ease-out ${
          collapsed ? 'lg:pl-[70px]' : 'lg:pl-[244px]'
        }`}
      >
        <Header
          title={meta.title}
          breadcrumbs={meta.breadcrumbs}
          user={user}
          apiConnected={apiConnected}
          notifications={notifications}
          onMarkAllRead={markAllNotificationsRead}
          onOpenMobileMenu={() => setMobileOpen(true)}
        />

        <main className="flex-1 w-full max-w-[1440px] mx-auto px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
