import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Check, Eye, EyeOff, GraduationCap, Info, ShieldCheck } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { validateEmail } from '../../utils/formatters';
import { Modal, PrimaryButton, SecondaryButton } from '../../components/common';

export function LoginPage() {
  const { login, addToast } = useApp();
  const navigate = useNavigate();

  const [role, setRole] = useState('teacher');
  const [email, setEmail] = useState(() => localStorage.getItem('gradelens_remember_email') || '');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [errors, setErrors] = useState({});
  const [authError, setAuthError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [forgotOpen, setForgotOpen] = useState(false);
  const [resetEmail, setResetEmail] = useState('');

  const switchRole = (nextRole) => {
    setRole(nextRole);
    setAuthError('');
    setErrors({});
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const nextErrors = {};
    if (!email.trim()) nextErrors.email = 'Email address is required.';
    else if (!validateEmail(email)) nextErrors.email = 'Enter a valid email address.';
    if (!password) nextErrors.password = 'Password is required.';
    else if (password.length < 6) nextErrors.password = 'Password must be at least 6 characters.';

    setErrors(nextErrors);
    setAuthError('');
    if (Object.keys(nextErrors).length > 0) return;

    setSubmitting(true);
    const result = await login({ email, password, role });
    setSubmitting(false);
    if (!result.ok) {
      setAuthError(result.error);
      return;
    }
    if (rememberMe) {
      localStorage.setItem('gradelens_remember_email', email.trim());
    } else {
      localStorage.removeItem('gradelens_remember_email');
    }
    navigate(result.user.role === 'teacher' ? '/teacher/dashboard' : '/student/dashboard');
  };

  const handleResetSubmit = (e) => {
    e.preventDefault();
    if (!validateEmail(resetEmail)) {
      addToast('Please enter a valid email address.', 'error');
      return;
    }
    addToast('Demo Mode: password reset emails are disabled without a backend.', 'info');
    setForgotOpen(false);
    setResetEmail('');
  };

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-[#F8FAFC]">
      {/* Left Institutional Brand Panel */}
      <div className="hidden lg:flex lg:w-[44%] xl:w-[42%] flex-col justify-between bg-navy-900 px-10 py-12 text-white">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-md bg-brand-600 text-white">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
              <path d="m9 15 2 2 4-4" />
            </svg>
          </div>
          <div>
            <p className="text-base font-semibold tracking-tight">GradeLens</p>
            <p className="text-xs text-slate-400">AI Answer Sheet Evaluation System</p>
          </div>
        </div>

        <div className="max-w-md space-y-6">
          <div>
            <h1 className="text-2xl font-semibold text-white leading-snug tracking-tight">
              Structured, explainable evaluation for descriptive answer sheets.
            </h1>
            <p className="mt-3 text-sm text-slate-300 leading-relaxed">
              Manage examination rubrics, inspect concept-level AI scoring, review flagged submissions, and share clear question-wise feedback with students.
            </p>
          </div>

          <ul className="space-y-3 text-sm text-slate-200">
            {[
              'Rubric-based partial marking with concept and keyword evidence',
              'Teacher review workspace with editable marks and manual-review flags',
              'Transparent student results and subject-wise analytics',
            ].map((item) => (
              <li key={item} className="flex items-start gap-2.5">
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded bg-white/10 text-brand-200">
                  <Check className="h-3.5 w-3.5" />
                </span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex items-center gap-2 text-xs text-slate-400">
          <ShieldCheck className="h-4 w-4 text-slate-400" />
          <span>GradeLens — Connected FastAPI + JWT Auth</span>
        </div>
      </div>

      {/* Right Sign-In Form */}
      <div className="flex flex-1 items-center justify-center px-4 py-10 sm:px-8">
        <div className="w-full max-w-[420px]">
          {/* Mobile brand mark */}
          <div className="mb-8 flex items-center gap-2.5 lg:hidden">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-navy-900 text-white">
              <GraduationCap className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-semibold text-navy-900">GradeLens</p>
              <p className="text-[11px] text-ink-muted">AI Answer Evaluation</p>
            </div>
          </div>

          <div className="surface-card p-6 sm:p-8">
            <div className="mb-6">
              <h2 className="text-xl font-semibold text-navy-900">Sign in</h2>
              <p className="mt-1 text-sm text-ink-muted">
                Choose your role and enter your account credentials.
              </p>
            </div>

            {/* Demo Mode honest notice */}
            <div className="mb-5 flex items-start gap-2 rounded-md border border-blue-200 bg-brand-50 px-3 py-2.5 text-xs text-brand-800">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-600" />
              <p className="leading-relaxed">
                <strong>Backend Authentication:</strong> Sign in with your registered email and password. Your account role (Teacher or Student) is always verified securely by the backend.
              </p>
            </div>

            {/* Role Toggle */}
            <div className="mb-5 grid grid-cols-2 gap-1 rounded-md border border-slate-200 bg-slate-100 p-1">
              {[
                { key: 'teacher', label: 'Teacher' },
                { key: 'student', label: 'Student' },
              ].map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => switchRole(opt.key)}
                  className={`rounded py-1.5 text-sm font-medium transition-colors ${
                    role === opt.key
                      ? 'bg-white text-navy-900 shadow-card'
                      : 'text-ink-muted hover:text-navy-900'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <form onSubmit={handleSubmit} className="space-y-4" noValidate>
              <div>
                <label htmlFor="login-email" className="form-label">
                  Email address
                </label>
                <input
                  id="login-email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    setErrors((prev) => ({ ...prev, email: '' }));
                  }}
                  placeholder="name@college.edu"
                  className={`form-input ${errors.email ? 'border-red-400' : ''}`}
                />
                {errors.email && <p className="mt-1 text-xs text-status-error">{errors.email}</p>}
              </div>

              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <label htmlFor="login-password" className="text-xs font-medium uppercase tracking-wide text-slate-600">
                    Password
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setResetEmail(email);
                      setForgotOpen(true);
                    }}
                    className="text-xs font-medium text-brand-600 hover:text-brand-700"
                  >
                    Forgot password?
                  </button>
                </div>
                <div className="relative">
                  <input
                    id="login-password"
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => {
                      setPassword(e.target.value);
                      setErrors((prev) => ({ ...prev, password: '' }));
                    }}
                    placeholder="Enter password"
                    className={`form-input pr-10 ${errors.password ? 'border-red-400' : ''}`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((s) => !s)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                {errors.password && <p className="mt-1 text-xs text-status-error">{errors.password}</p>}
              </div>

              <label className="flex items-center gap-2 text-sm text-ink-muted cursor-pointer">
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                />
                <span>Remember me on this device</span>
              </label>

              {authError && (
                <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-status-error">
                  {authError}
                </div>
              )}

              <PrimaryButton type="submit" className="w-full py-2.5" disabled={submitting}>
                {submitting ? 'Signing in...' : `Sign in as ${role === 'teacher' ? 'Teacher' : 'Student'}`}
              </PrimaryButton>
            </form>

            <p className="mt-6 text-center text-sm text-ink-muted">
              New to GradeLens?{' '}
              <Link to="/register" className="font-medium text-brand-600 hover:text-brand-700">
                Create an account
              </Link>
            </p>
          </div>
        </div>
      </div>

      {/* Forgot password modal */}
      <Modal
        isOpen={forgotOpen}
        onClose={() => setForgotOpen(false)}
        title="Reset password"
        subtitle="Enter your institutional email address"
        size="sm"
        footer={
          <>
            <SecondaryButton onClick={() => setForgotOpen(false)}>Cancel</SecondaryButton>
            <PrimaryButton onClick={handleResetSubmit}>Send reset link</PrimaryButton>
          </>
        }
      >
        <form onSubmit={handleResetSubmit} className="space-y-3">
          <label htmlFor="reset-email" className="form-label">
            Email address
          </label>
          <input
            id="reset-email"
            type="email"
            value={resetEmail}
            onChange={(e) => setResetEmail(e.target.value)}
            placeholder="name@college.edu"
            className="form-input"
          />
          <p className="text-xs text-ink-muted">
            Note: Password reset email delivery will be connected with the backend authentication service in Phase 5.
          </p>
        </form>
      </Modal>
    </div>
  );
}
