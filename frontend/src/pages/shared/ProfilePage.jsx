import { useState } from 'react';
import { Save } from 'lucide-react';
import { useApp } from '../../context/AppContext';
import { getInitials, validateEmail } from '../../utils/formatters';
import { InputField, PageTitle, PrimaryButton } from '../../components/common';

export function ProfilePage() {
  const { user, updateProfile } = useApp();
  const [form, setForm] = useState({
    name: user?.name || '',
    email: user?.email || '',
    institution: user?.institution || '',
  });
  const [errors, setErrors] = useState({});

  const [saving, setSaving] = useState(false);

  const handleSave = async (e) => {
    e.preventDefault();
    const next = {};
    if (!form.name.trim()) next.name = 'Full name is required.';
    if (!form.email.trim()) next.email = 'Email is required.';
    else if (!validateEmail(form.email)) next.email = 'Enter a valid email address.';
    if (!form.institution.trim()) next.institution = 'Institution is required.';
    setErrors(next);
    if (Object.keys(next).length > 0) return;
    setSaving(true);
    await updateProfile({
      name: form.name.trim(),
      email: form.email.trim(),
      institution: form.institution.trim(),
    });
    setSaving(false);
  };

  return (
    <div className="max-w-2xl">
      <PageTitle
        title="Account Profile"
        subtitle="Manage your personal information and institutional details."
      />

      <div className="surface-card p-6 space-y-6">
        <div className="flex items-center gap-4 border-b border-slate-200 pb-5">
          <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-navy-900 text-lg font-semibold text-white">
            {getInitials(user?.name)}
          </div>
          <div>
            <h2 className="text-base font-semibold text-navy-900">{user?.name}</h2>
            <p className="text-sm text-ink-muted">{user?.email}</p>
            <div className="mt-1.5 flex flex-wrap items-center gap-2">
              <span className="rounded border border-brand-200 bg-brand-50 px-2 py-0.5 text-xs font-medium capitalize text-brand-700">
                {user?.role}
              </span>
              {(user?.rollNumber || user?.employeeId) && (
                <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-xs font-mono text-slate-700">
                  {user.rollNumber || user.employeeId}
                </span>
              )}
            </div>
          </div>
        </div>

        <form onSubmit={handleSave} className="space-y-4">
          <InputField
            label="Full Name"
            required
            value={form.name}
            onChange={(e) => {
              setForm({ ...form, name: e.target.value });
              setErrors({ ...errors, name: '' });
            }}
            error={errors.name}
          />
          <InputField
            label="Email Address"
            type="email"
            required
            value={form.email}
            onChange={(e) => {
              setForm({ ...form, email: e.target.value });
              setErrors({ ...errors, email: '' });
            }}
            error={errors.email}
          />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <InputField
              label="Role"
              value={user?.role === 'teacher' ? 'Teacher / Instructor' : 'Student'}
              disabled
            />
            <InputField
              label="Institution"
              required
              value={form.institution}
              onChange={(e) => {
                setForm({ ...form, institution: e.target.value });
                setErrors({ ...errors, institution: '' });
              }}
              error={errors.institution}
            />
          </div>

          <div className="flex justify-end border-t border-slate-200 pt-4">
            <PrimaryButton type="submit" disabled={saving}>
              <Save className="h-4 w-4" />
              {saving ? 'Saving...' : 'Save Changes'}
            </PrimaryButton>
          </div>
        </form>
      </div>
    </div>
  );
}
