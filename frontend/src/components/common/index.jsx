import { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  FileText,
  Info,
  Loader2,
  Upload,
  X,
} from 'lucide-react';

export function PageTitle({ title, subtitle, actions }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between mb-6">
      <div>
        <h1 className="text-xl font-semibold text-navy-900 tracking-tight">{title}</h1>
        {subtitle && <p className="mt-0.5 text-sm text-ink-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function StatCard({ label, value, helper, icon: Icon, tone = 'blue' }) {
  const toneStyles = {
    blue: 'bg-brand-50 text-brand-600',
    navy: 'bg-slate-100 text-navy-900',
    success: 'bg-green-50 text-status-success',
    warning: 'bg-amber-50 text-status-warning',
    error: 'bg-red-50 text-status-error',
  };
  return (
    <div className="surface-card p-4 sm:p-5 flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">{label}</p>
        <p className="mt-1.5 text-2xl font-semibold text-navy-900 tabular-nums">{value}</p>
        {helper && <p className="mt-1 text-xs text-ink-muted">{helper}</p>}
      </div>
      {Icon && (
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-md ${
            toneStyles[tone] || toneStyles.blue
          }`}
        >
          <Icon className="h-[18px] w-[18px]" strokeWidth={1.8} />
        </div>
      )}
    </div>
  );
}

export function StatusBadge({ status }) {
  const styles = {
    active: { label: 'Active', cls: 'bg-brand-50 text-brand-700 border-brand-200' },
    upcoming: { label: 'Upcoming', cls: 'bg-slate-100 text-slate-700 border-slate-200' },
    completed: { label: 'Completed', cls: 'bg-green-50 text-green-700 border-green-200' },
    evaluated: { label: 'Evaluated', cls: 'bg-green-50 text-green-700 border-green-200' },
    approved: { label: 'Approved', cls: 'bg-green-50 text-green-700 border-green-200' },
    pending: { label: 'Pending', cls: 'bg-amber-50 text-amber-700 border-amber-200' },
    needs_review: { label: 'Manual Review', cls: 'bg-red-50 text-red-700 border-red-200' },
    submitted: { label: 'Submitted', cls: 'bg-brand-50 text-brand-700 border-brand-200' },
    draft: { label: 'Draft', cls: 'bg-slate-100 text-slate-600 border-slate-200' },
  };
  const cfg = styles[status] || {
    label: String(status || 'Unknown'),
    cls: 'bg-slate-100 text-slate-600 border-slate-200',
  };
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium whitespace-nowrap ${cfg.cls}`}
    >
      {cfg.label}
    </span>
  );
}

export function PrimaryButton({ children, className = '', type = 'button', ...props }) {
  return (
    <button type={type} className={`btn-primary ${className}`} {...props}>
      {children}
    </button>
  );
}

export function SecondaryButton({ children, className = '', type = 'button', ...props }) {
  return (
    <button type={type} className={`btn-secondary ${className}`} {...props}>
      {children}
    </button>
  );
}

export function InputField({
  label,
  id,
  error,
  helper,
  required,
  className = '',
  as = 'input',
  children,
  ...props
}) {
  const inputId = id || (label ? label.toLowerCase().replace(/\s+/g, '-') : undefined);
  const Component = as;
  return (
    <div className={className}>
      {label && (
        <label htmlFor={inputId} className="form-label">
          {label}
          {required && <span className="ml-0.5 text-status-error">*</span>}
        </label>
      )}
      <Component
        id={inputId}
        className={`form-input ${error ? 'border-red-400 focus:border-red-500 focus:ring-red-500/15' : ''}`}
        {...props}
      >
        {children}
      </Component>
      {error ? (
        <p className="mt-1 flex items-center gap-1 text-xs text-status-error">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          <span>{error}</span>
        </p>
      ) : helper ? (
        <p className="mt-1 text-xs text-ink-muted">{helper}</p>
      ) : null}
    </div>
  );
}

export function DataTable({ columns, rows, emptyTitle = 'No records found', emptyMessage = '', rowKey = 'id' }) {
  if (!rows || rows.length === 0) {
    return <EmptyState title={emptyTitle} message={emptyMessage} />;
  }
  return (
    <div className="overflow-x-auto">
      <table className="data-table">
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col.key} className={col.headerClassName || ''}>
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, idx) => (
            <tr key={row[rowKey] ?? idx}>
              {columns.map((col) => (
                <td key={col.key} className={col.cellClassName || ''}>
                  {col.render ? col.render(row) : row[col.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ChartCard({ title, subtitle, action, children, className = '' }) {
  return (
    <div className={`surface-card p-5 ${className}`}>
      <div className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-navy-900">{title}</h3>
          {subtitle && <p className="mt-0.5 text-xs text-ink-muted">{subtitle}</p>}
        </div>
        {action}
      </div>
      <div className="w-full">{children}</div>
    </div>
  );
}

export function EmptyState({ icon: Icon = FileText, title, message, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-white px-6 py-10 text-center">
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-md bg-slate-100 text-slate-500">
        <Icon className="h-5 w-5" strokeWidth={1.7} />
      </div>
      <p className="text-sm font-semibold text-navy-900">{title}</p>
      {message && <p className="mt-1 max-w-sm text-xs text-ink-muted">{message}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function LoadingState({ label = 'Loading...' }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-12 text-sm text-ink-muted">
      <Loader2 className="h-4 w-4 animate-spin text-brand-600" />
      <span>{label}</span>
    </div>
  );
}

export function Modal({ isOpen, onClose, title, subtitle, size = 'md', children, footer }) {
  useEffect(() => {
    if (!isOpen) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [isOpen, onClose]);

  if (!isOpen) return null;
  const maxWidth = {
    sm: 'max-w-md',
    md: 'max-w-xl',
    lg: 'max-w-3xl',
    xl: 'max-w-4xl',
  }[size];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/40 p-4 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="modal-title"
      onClick={onClose}
    >
      <div
        className={`animate-modal w-full ${maxWidth} max-h-[90vh] flex flex-col rounded-lg border border-slate-200 bg-white shadow-popover`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-5 py-4">
          <div>
            <h2 id="modal-title" className="text-base font-semibold text-navy-900">
              {title}
            </h2>
            {subtitle && <p className="mt-0.5 text-xs text-ink-muted">{subtitle}</p>}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="overflow-y-auto px-5 py-4 flex-1">{children}</div>
        {footer && (
          <div className="flex items-center justify-end gap-2 border-t border-slate-200 bg-slate-50/70 px-5 py-3 rounded-b-lg">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}

export function ConfirmDialog({
  isOpen,
  onClose,
  onConfirm,
  title = 'Confirm action',
  message,
  confirmLabel = 'Confirm',
  destructive = false,
}) {
  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={title}
      size="sm"
      footer={
        <>
          <SecondaryButton onClick={onClose}>Cancel</SecondaryButton>
          <button
            type="button"
            className={destructive ? 'btn-danger' : 'btn-primary'}
            onClick={() => {
              onConfirm();
              onClose();
            }}
          >
            {confirmLabel}
          </button>
        </>
      }
    >
      <div className="flex items-start gap-3">
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-md ${
            destructive ? 'bg-red-50 text-status-error' : 'bg-amber-50 text-status-warning'
          }`}
        >
          <AlertTriangle className="h-4 w-4" />
        </div>
        <p className="text-sm text-ink-main leading-relaxed">{message}</p>
      </div>
    </Modal>
  );
}

export function ToastContainer({ toasts, onDismiss }) {
  if (!toasts || toasts.length === 0) return null;
  const iconMap = {
    success: <CheckCircle2 className="h-4 w-4 text-status-success shrink-0" />,
    warning: <AlertTriangle className="h-4 w-4 text-status-warning shrink-0" />,
    error: <AlertCircle className="h-4 w-4 text-status-error shrink-0" />,
    info: <Info className="h-4 w-4 text-brand-600 shrink-0" />,
  };
  return (
    <div className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2 max-w-sm w-full pointer-events-none px-4 sm:px-0">
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className="animate-toast pointer-events-auto flex items-center gap-2.5 rounded-md border border-slate-200 bg-white px-3.5 py-2.5 text-sm text-ink-main shadow-popover"
          role="status"
        >
          {iconMap[toast.type] || iconMap.info}
          <span className="flex-1 text-xs sm:text-sm font-medium">{toast.message}</span>
          <button
            type="button"
            onClick={() => onDismiss(toast.id)}
            className="rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            aria-label="Dismiss notification"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ))}
    </div>
  );
}

export function FileUpload({ onFileSelect, accept = '.pdf,.jpg,.jpeg,.png', error, disabled }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (files) => {
    if (!files || files.length === 0) return;
    onFileSelect(files[0]);
  };

  return (
    <div>
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        onClick={() => !disabled && inputRef.current?.click()}
        onKeyDown={(e) => {
          if (!disabled && (e.key === 'Enter' || e.key === ' ')) {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (!disabled) handleFiles(e.dataTransfer.files);
        }}
        className={`flex flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 text-center cursor-pointer transition-colors ${
          dragging
            ? 'border-brand-600 bg-brand-50'
            : error
            ? 'border-red-300 bg-red-50/40'
            : 'border-slate-300 bg-slate-50/60 hover:border-brand-500 hover:bg-brand-50/30'
        } ${disabled ? 'opacity-60 cursor-not-allowed' : ''}`}
      >
        <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-md border border-slate-200 bg-white text-brand-600">
          <Upload className="h-5 w-5" strokeWidth={1.8} />
        </div>
        <p className="text-sm font-medium text-navy-900">
          Drag and drop your answer sheet here, or{' '}
          <span className="text-brand-600 underline underline-offset-2">browse files</span>
        </p>
        <p className="mt-1 text-xs text-ink-muted">Supported formats: PDF, JPG, JPEG, PNG (max 15 MB)</p>
        <input
          ref={inputRef}
          type="file"
          accept={accept}
          className="hidden"
          disabled={disabled}
          onChange={(e) => {
            handleFiles(e.target.files);
            e.target.value = '';
          }}
        />
      </div>
      {error && (
        <p className="mt-2 flex items-center gap-1.5 text-xs text-status-error">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          <span>{error}</span>
        </p>
      )}
    </div>
  );
}
