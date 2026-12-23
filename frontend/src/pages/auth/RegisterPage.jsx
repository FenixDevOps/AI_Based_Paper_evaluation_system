import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Eye, EyeOff, Info } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { validateEmail } from '../../utils/formatters';
import { PrimaryButton } from '../../components/common';

export function RegisterPage() {
  const { register } = useApp();
  const navigate = useNavigate();

  const [form, setForm] = useState({
    name: '',
    email: '',
    password: '',
    confirmPassword: '',
    role: 'student',
    institution: '',
  });
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [errors, setErrors] = useState({});
  const [submitError, setSubmitError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleChange = (field, value) => {
    setForm((prev) => ({ ...prev, [field]: value }));
    setErrors((prev) => ({ ...prev, [field]: '' }));
    setSubmitError('');
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const next = {};
    if (!form.name.trim() || form.name.trim().length < 2) {
      next.name = 'Enter your full name.';
    }
    if (!form.email.trim()) next.email = 'Email address is required.';
    else if (!validateEmail(form.email)) next.email = 'Enter a valid email address.';
    if (!form.institution.trim()) next.institution = 'College or institution name is required.';
    if (!form.password) next.password = 'Password is required.';
    else if (form.password.length < 6) next.password = 'Password must be at least 6 characters.';
    if (!form.confirmPassword) next.confirmPassword = 'Confirm your password.';
    else if (form.confirmPassword !== form.password) next.confirmPassword = 'Passwords do not match.';

    setErrors(next);
    if (Object.keys(next).length > 0) return;

    setSubmitting(true);
    const result = await register(form);
    setSubmitting(false);
    if (!result.ok) {
      setSubmitError(result.error);
      return;
    }
    navigate(result.user.role === 'teacher' ? '/teacher/dashboard' : '/student/dashboard');
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F8FAFC] px-4 py-10">
      <div className="w-full max-w-[480px]">
        <div className="mb-6 flex items-center justify-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-navy-900 text-white">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
              <path d="m9 15 2 2 4-4" />
            </svg>
          </div>
          <div className="leading-tight">
            <p className="text-sm font-semibold text-navy-900">GradeLens</p>
            <p className="text-[11px] text-ink-muted">AI Answer Sheet Evaluation System</p>
          </div>
        </div>

        <div className="surface-card p-6 sm:p-8">
          <div className="mb-5">
            <h1 className="text-xl font-semibold text-navy-900">Create account</h1>
            <p className="mt-1 text-sm text-ink-muted">
              Register as a teacher or student to explore the workspace.
            </p>
          </div>

          <div className="mb-5 flex items-start gap-2 rounded-md border border-blue-200 bg-brand-50 px-3 py-2.5 text-xs text-brand-800">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-600" />
            <p>
              <strong>Secure Registration:</strong> Your account is created on the FastAPI backend with bcrypt password hashing and JWT authentication.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div>
              <label htmlFor="reg-name" className="form-label">
                Full name *
              </label>
              <input
                id="reg-name"
                type="text"
                value={form.name}
                onChange={(e) => handleChange('name', e.target.value)}
                placeholder="e.g. Ananya Verma"
                className={`form-input ${errors.name ? 'border-red-400' : ''}`}
              />
              {errors.name && <p className="mt-1 text-xs text-status-error">{errors.name}</p>}
            </div>

            <div>
              <label htmlFor="reg-email" className="form-label">
                Email address *
              </label>
              <input
                id="reg-email"
                type="email"
                value={form.email}
                onChange={(e) => handleChange('email', e.target.value)}
                placeholder="ananya@college.edu"
                className={`form-input ${errors.email ? 'border-red-400' : ''}`}
              />
              {errors.email && <p className="mt-1 text-xs text-status-error">{errors.email}</p>}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="reg-role" className="form-label">
                  Role *
                </label>
                <select
                  id="reg-role"
                  value={form.role}
                  onChange={(e) => handleChange('role', e.target.value)}
                  className="form-input"
                >
                  <option value="student">Student</option>
                  <option value="teacher">Teacher</option>
                </select>
              </div>
              <div>
                <label htmlFor="reg-inst" className="form-label">
                  College / Institution *
                </label>
                <input
                  id="reg-inst"
                  type="text"
                  value={form.institution}
                  onChange={(e) => handleChange('institution', e.target.value)}
                  placeholder="ABC Institute of Tech"
                  className={`form-input ${errors.institution ? 'border-red-400' : ''}`}
                />
                {errors.institution && <p className="mt-1 text-xs text-status-error">{errors.institution}</p>}
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="reg-pass" className="form-label">
                  Password *
                </label>
                <div className="relative">
                  <input
                    id="reg-pass"
                    type={showPassword ? 'text' : 'password'}
                    value={form.password}
                    onChange={(e) => handleChange('password', e.target.value)}
                    placeholder="Min. 6 characters"
                    className={`form-input pr-9 ${errors.password ? 'border-red-400' : ''}`}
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

              <div>
                <label htmlFor="reg-confirm" className="form-label">
                  Confirm password *
                </label>
                <div className="relative">
                  <input
                    id="reg-confirm"
                    type={showConfirm ? 'text' : 'password'}
                    value={form.confirmPassword}
                    onChange={(e) => handleChange('confirmPassword', e.target.value)}
                    placeholder="Repeat password"
                    className={`form-input pr-9 ${errors.confirmPassword ? 'border-red-400' : ''}`}
                  />
                  <button
                    type="button"
                    onClick={() => setShowConfirm((s) => !s)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    aria-label={showConfirm ? 'Hide confirm password' : 'Show confirm password'}
                  >
                    {showConfirm ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
                {errors.confirmPassword && (
                  <p className="mt-1 text-xs text-status-error">{errors.confirmPassword}</p>
                )}
              </div>
            </div>

            {submitError && (
              <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-status-error">
                {submitError}
              </div>
            )}

            <PrimaryButton type="submit" className="w-full py-2.5" disabled={submitting}>
              {submitting ? 'Creating account...' : 'Create account'}
            </PrimaryButton>
          </form>

          <p className="mt-6 text-center text-sm text-ink-muted">
            Already have an account?{' '}
            <Link to="/login" className="font-medium text-brand-600 hover:text-brand-700">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
