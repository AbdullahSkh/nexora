import React, { useEffect, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { AlertCircle, ArrowRight } from 'lucide-react';
import { useAuthStore } from '../../stores/authStore';
import AuthShell from './AuthShell';
import PasswordInput from './PasswordInput';

export default function LoginPage() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const { login, loading, error, clearError } = useAuthStore();
  const navigate = useNavigate();

  useEffect(() => clearError(), []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await login(email, password);
      navigate('/');
    } catch {
      // error is surfaced through the store
    }
  };

  return (
    <AuthShell>
      <h1 className="auth-title">Welcome back</h1>
      <p className="auth-subtitle">Sign in to continue to your workspace.</p>

      <form className="auth-form" onSubmit={handleSubmit}>
        {error && (
          <div className="error-msg" role="alert">
            <AlertCircle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
            {error}
          </div>
        )}
        <div className="form-group">
          <label className="form-label" htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            className="form-input"
            placeholder="you@company.com"
            autoComplete="email"
            autoFocus
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="password">Password</label>
          <PasswordInput
            id="password"
            placeholder="Your password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </div>
        <button type="submit" className="btn btn-primary w-full" disabled={loading} style={{ marginTop: 4 }}>
          {loading ? <span className="spinner" /> : <>Sign in <ArrowRight size={15} /></>}
        </button>
      </form>

      <p className="auth-footer">
        New to Nexora? <Link to="/register">Create a workspace</Link>
      </p>
    </AuthShell>
  );
}
