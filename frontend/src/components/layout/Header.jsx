import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bell, ChevronRight, Menu } from 'lucide-react';
import { getInitials } from '../../utils/formatters';

export function Header({
  title,
  breadcrumbs = [],
  user,
  apiConnected = null,
  notifications = [],
  onMarkAllRead,
  onOpenMobileMenu,
}) {
  const [notifOpen, setNotifOpen] = useState(false);
  const popRef = useRef(null);

  const roleNotifications = notifications.filter((n) => n.role === user?.role);
  const unreadCount = roleNotifications.filter((n) => !n.read).length;

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (popRef.current && !popRef.current.contains(e.target)) {
        setNotifOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 sm:px-6 lg:px-8">
      {/* Left: mobile toggle + breadcrumbs/title */}
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="rounded-md p-1.5 text-ink-muted hover:bg-slate-100 hover:text-ink-main lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <div className="min-w-0">
          {breadcrumbs.length > 0 && (
            <nav aria-label="Breadcrumb" className="hidden sm:flex items-center gap-1 text-xs text-ink-muted mb-0.5">
              {breadcrumbs.map((crumb, idx) => (
                <span key={`${crumb.label}-${idx}`} className="inline-flex items-center gap-1">
                  {idx > 0 && <ChevronRight className="h-3 w-3 text-slate-400" />}
                  {crumb.to ? (
                    <Link to={crumb.to} className="hover:text-brand-600">
                      {crumb.label}
                    </Link>
                  ) : (
                    <span className="text-ink-main font-medium">{crumb.label}</span>
                  )}
                </span>
              ))}
            </nav>
          )}
          <p className="truncate text-sm sm:text-base font-semibold text-navy-900">{title}</p>
        </div>
      </div>

      {/* Right: API status indicator + notifications + user profile */}
      <div className="flex items-center gap-2 sm:gap-3 shrink-0">
        {apiConnected !== null && (
          <span
            className={`hidden md:inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[11px] font-medium ${
              apiConnected
                ? 'border-green-200 bg-green-50 text-green-800'
                : 'border-red-200 bg-red-50 text-red-700'
            }`}
            title={
              apiConnected
                ? 'Connected to the FastAPI backend with real OCR and AI evaluation.'
                : 'Unable to reach the FastAPI backend server.'
            }
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                apiConnected ? 'bg-status-success' : 'bg-status-error'
              }`}
            />
            {apiConnected ? 'API Connected' : 'API Offline'}
          </span>
        )}

        {/* Notifications */}
        <div className="relative" ref={popRef}>
          <button
            type="button"
            onClick={() => setNotifOpen((open) => !open)}
            className="relative rounded-md p-2 text-ink-muted hover:bg-slate-100 hover:text-navy-900"
            aria-label="Notifications"
          >
            <Bell className="h-[18px] w-[18px]" strokeWidth={1.8} />
            {unreadCount > 0 && (
              <span className="absolute right-1.5 top-1.5 flex h-2 w-2 rounded-full bg-status-error ring-2 ring-white" />
            )}
          </button>

          {notifOpen && (
            <div className="animate-modal absolute right-0 mt-2 w-80 max-w-[90vw] rounded-lg border border-slate-200 bg-white shadow-popover z-40">
              <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
                <p className="text-xs font-semibold uppercase tracking-wide text-navy-900">
                  Notifications ({unreadCount} unread)
                </p>
                {unreadCount > 0 && (
                  <button
                    type="button"
                    onClick={() => onMarkAllRead(user?.role)}
                    className="text-xs font-medium text-brand-600 hover:text-brand-700"
                  >
                    Mark all read
                  </button>
                )}
              </div>
              <div className="max-h-72 overflow-y-auto divide-y divide-slate-100">
                {roleNotifications.length === 0 ? (
                  <p className="px-4 py-6 text-center text-xs text-ink-muted">
                    No notifications yet.
                  </p>
                ) : (
                  roleNotifications.map((n) => (
                    <div
                      key={n.id}
                      className={`px-4 py-3 ${n.read ? 'bg-white' : 'bg-brand-50/40'}`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-xs font-semibold text-navy-900">{n.title}</p>
                        <span className="text-[11px] text-slate-400 whitespace-nowrap">{n.time}</span>
                      </div>
                      <p className="mt-0.5 text-xs text-ink-muted leading-relaxed">{n.message}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>

        <div className="hidden sm:block h-6 w-px bg-slate-200" />

        {/* Profile link */}
        <Link
          to="/profile"
          className="flex items-center gap-2.5 rounded-md px-1.5 py-1 hover:bg-slate-50"
        >
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-navy-900 text-xs font-semibold text-white">
            {getInitials(user?.name)}
          </div>
          <div className="hidden sm:block text-left leading-tight">
            <p className="text-xs font-semibold text-navy-900 max-w-[140px] truncate">
              {user?.name || 'User'}
            </p>
            <p className="text-[11px] text-ink-muted capitalize">{user?.role || 'Guest'}</p>
          </div>
        </Link>
      </div>
    </header>
  );
}
