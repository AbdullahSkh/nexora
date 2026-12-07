import React, { useEffect, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { AlertCircle, ArrowRight } from 'lucide-react';
import { useAuthStore } from '../../stores/authStore';
import AuthShell from './AuthShell';
import PasswordInput from './PasswordInput';

export default function RegisterPage() {
  const [form, setForm] = useState({
    organization_name: '',
    user_email: '',
    password: '',
    first_name: '',
    last_name: '',
  });
  const { register, loading, error, clearError } = useAuthStore();
  const navigate = useNavigate();

  useEffect(() => clearError(), []);

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await register(form);
      navigate('/');
    } catch {
      // error is surfaced through the store
    }
  };

  return (
    <AuthShell>
      <h1 className="auth-title">Create your workspace</h1>
      <p className="auth-subtitle">Set up your organization in under a minute.</p>

      <form className="auth-form" onSubmit={handleSubmit}>
        {error && (
          <div className="error-msg" role="alert">
            <AlertCircle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
            {error}
          </div>
        )}
        <div className="form-group">
          <label className="form-label" htmlFor="org-name">Organization name</label>
          <input id="org-name" className="form-input" placeholder="Acme Inc." autoFocus value={form.organization_name} onChange={set('organization_name')} required />
        </div>
        <div className="form-row">
          <div className="form-group">
            <label className="form-label" htmlFor="first-name">First name</label>
            <input id="first-name" className="form-input" placeholder="Jane" autoComplete="given-name" value={form.first_name} onChange={set('first_name')} required />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="last-name">Last name</label>
            <input id="last-name" className="form-input" placeholder="Doe" autoComplete="family-name" value={form.last_name} onChange={set('last_name')} required />
          </div>
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="reg-email">Work email</label>
          <input id="reg-email" type="email" className="form-input" placeholder="jane@acme.com" autoComplete="email" value={form.user_email} onChange={set('user_email')} required />
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="reg-password">Password</label>
          <PasswordInput id="reg-password" placeholder="At least 8 characters" autoComplete="new-password" value={form.password} onChange={set('password')} required minLength={8} />
        </div>
        <button type="submit" className="btn btn-primary w-full" disabled={loading} style={{ marginTop: 4 }}>
          {loading ? <span className="spinner" /> : <>Create workspace <ArrowRight size={15} /></>}
        </button>
      </form>

      <p className="auth-footer">
        Already have an account? <Link to="/login">Sign in</Link>
      </p>
    </AuthShell>
  );
}
