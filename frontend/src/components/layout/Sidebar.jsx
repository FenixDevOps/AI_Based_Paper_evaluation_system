import { NavLink } from 'react-router-dom';
import {
  BarChart3,
  BookOpen,
  ClipboardCheck,
  FileSpreadsheet,
  LayoutDashboard,
  ListChecks,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  Upload,
  User,
  X,
} from 'lucide-react';

export const TEACHER_NAV = [
  { to: '/teacher/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/teacher/examinations', label: 'Examinations', icon: BookOpen },
  { to: '/teacher/questions', label: 'Question Bank', icon: ListChecks },
  { to: '/teacher/evaluations', label: 'AI Evaluations', icon: ClipboardCheck },
  { to: '/teacher/results', label: 'Results', icon: FileSpreadsheet },
  { to: '/teacher/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/profile', label: 'Profile', icon: User },
];

export const STUDENT_NAV = [
  { to: '/student/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/student/examinations', label: 'Examinations', icon: BookOpen },
  { to: '/student/upload', label: 'Upload Sheet', icon: Upload },
  { to: '/student/evaluations', label: 'My Evaluations', icon: ClipboardCheck },
  { to: '/student/results', label: 'Results', icon: FileSpreadsheet },
  { to: '/profile', label: 'Profile', icon: User },
];

function BrandMark() {
  return (
    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-brand-600 text-white">
      <svg
        width="18"
        height="18"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <polyline points="14 2 14 8 20 8" />
        <path d="m9 15 2 2 4-4" />
      </svg>
    </div>
  );
}

export function Sidebar({
  role,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  onLogout,
}) {
  const navItems = role === 'teacher' ? TEACHER_NAV : STUDENT_NAV;

  const content = (isMobile = false) => (
    <div className="flex h-full flex-col bg-navy-900 text-slate-200 select-none">
      {/* Brand Header */}
      <div
        className={`flex h-16 items-center border-b border-white/10 ${
          collapsed && !isMobile ? 'justify-center px-2' : 'justify-between px-4'
        }`}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <BrandMark />
          {(!collapsed || isMobile) && (
            <div className="min-w-0 leading-tight">
              <p className="truncate text-sm font-semibold text-white tracking-tight">GradeLens</p>
              <p className="truncate text-[11px] text-slate-400">Answer Evaluation</p>
            </div>
          )}
        </div>
        {isMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-md p-1 text-slate-400 hover:bg-white/10 hover:text-white"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        ) : (
          !collapsed && (
            <button
              type="button"
              onClick={onToggleCollapse}
              className="rounded-md p-1 text-slate-400 hover:bg-white/10 hover:text-white"
              aria-label="Collapse sidebar"
              title="Collapse sidebar"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )
        )}
      </div>

      {/* Expand button when collapsed */}
      {collapsed && !isMobile && (
        <div className="flex justify-center pt-3">
          <button
            type="button"
            onClick={onToggleCollapse}
            className="rounded-md p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"
            aria-label="Expand sidebar"
            title="Expand sidebar"
          >
            <PanelLeftOpen className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* Role label */}
      {(!collapsed || isMobile) && (
        <div className="px-4 pt-5 pb-2">
          <p className="text-[10px] font-semibold uppercase tracking-widest text-slate-400">
            {role === 'teacher' ? 'Instructor Portal' : 'Student Portal'}
          </p>
        </div>
      )}

      {/* Navigation Links */}
      <nav className={`flex-1 space-y-1 overflow-y-auto px-2.5 ${collapsed && !isMobile ? 'pt-3' : ''}`} aria-label="Main navigation">
        {navItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            onClick={() => isMobile && onCloseMobile()}
            title={collapsed && !isMobile ? label : undefined}
            className={({ isActive }) =>
              `relative flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium transition-colors ${
                collapsed && !isMobile ? 'justify-center px-2' : ''
              } ${
                isActive
                  ? 'bg-navy-800 text-white'
                  : 'text-slate-300 hover:bg-white/5 hover:text-white'
              }`
            }
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  <span className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-brand-500" />
                )}
                <Icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.8} />
                {(!collapsed || isMobile) && <span className="truncate">{label}</span>}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Bottom logout */}
      <div className="border-t border-white/10 p-2.5">
        <button
          type="button"
          onClick={onLogout}
          title={collapsed && !isMobile ? 'Sign out' : undefined}
          className={`flex w-full items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium text-slate-300 hover:bg-white/5 hover:text-white ${
            collapsed && !isMobile ? 'justify-center px-2' : ''
          }`}
        >
          <LogOut className="h-[18px] w-[18px] shrink-0" strokeWidth={1.8} />
          {(!collapsed || isMobile) && <span>Sign out</span>}
        </button>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={`hidden lg:flex lg:flex-col lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 transition-[width] duration-200 ease-out ${
          collapsed ? 'lg:w-[70px]' : 'lg:w-[244px]'
        }`}
      >
        {content(false)}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-navy-900/50 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative flex w-64 max-w-[82vw] flex-col z-10 shadow-xl">
            {content(true)}
          </aside>
        </div>
      )}
    </>
  );
}
