import React, { useEffect, useState } from 'react';
import { Mail, Building2, CalendarDays, ShieldCheck, KeyRound, Save } from 'lucide-react';
import api, { getErrorMessage } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import { toast } from '../../components/Toast';
import PasswordInput from '../auth/PasswordInput';

export default function ProfilePage() {
  const { user, setUser } = useAuthStore();
  const [orgName, setOrgName] = useState<string>('—');
  const [names, setNames] = useState({ first_name: '', last_name: '' });
  const [saving, setSaving] = useState(false);
  const [pw, setPw] = useState({ current_password: '', new_password: '', confirm: '' });
  const [changingPw, setChangingPw] = useState(false);

  useEffect(() => {
    api.get('/organizations/me').then(({ data }) => setOrgName(data.name)).catch(() => {});
  }, []);

  useEffect(() => {
    if (user) setNames({ first_name: user.first_name ?? '', last_name: user.last_name ?? '' });
  }, [user]);

  if (!user) {
    return (
      <div className="card" style={{ display: 'grid', gap: 12 }}>
        <span className="skeleton" style={{ width: 200, height: 24 }} />
        <span className="skeleton" style={{ width: 300, height: 14 }} />
      </div>
    );
  }

  const fullName = [user.first_name, user.last_name].filter(Boolean).join(' ') || user.email;
  const initials = `${user.first_name?.[0] ?? ''}${user.last_name?.[0] ?? ''}` || user.email[0];
  const memberSince = user.created_at
    ? new Date(user.created_at).toLocaleDateString(undefined, { year: 'numeric', month: 'long', day: 'numeric' })
    : '—';
  const namesDirty = names.first_name !== (user.first_name ?? '') || names.last_name !== (user.last_name ?? '');

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const { data } = await api.patch('/users/me', names);
      setUser(data);
      toast.success('Profile updated');
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not update profile'));
    } finally {
      setSaving(false);
    }
  }

  async function changePassword(e: React.FormEvent) {
    e.preventDefault();
    if (pw.new_password !== pw.confirm) {
      toast.error('New passwords do not match');
      return;
    }
    setChangingPw(true);
    try {
      await api.post('/users/me/password', {
        current_password: pw.current_password,
        new_password: pw.new_password,
      });
      setPw({ current_password: '', new_password: '', confirm: '' });
      toast.success('Password changed');
    } catch (err) {
      toast.error(getErrorMessage(err, 'Could not change password'));
    } finally {
      setChangingPw(false);
    }
  }

  return (
    <div>
      <section className="profile-hero">
        <div className="avatar">{initials}</div>
        <div style={{ minWidth: 0 }}>
          <h1 className="profile-name">{fullName}</h1>
          <div className="profile-meta">
            <span><Mail size={14} /> {user.email}</span>
            <span><Building2 size={14} /> {orgName}</span>
            <span><CalendarDays size={14} /> Joined {memberSince}</span>
          </div>
        </div>
        <span className={`badge ${user.is_superuser ? 'badge-purple' : 'badge-neutral'}`} style={{ marginLeft: 'auto' }}>
          <ShieldCheck size={12} /> {user.is_superuser ? 'Admin' : 'Member'}
        </span>
      </section>

      <div className="profile-grid">
        <div style={{ display: 'grid', gap: 16 }}>
          <form className="card" onSubmit={saveProfile}>
            <h2 className="card-title">Personal information</h2>
            <p className="card-subtitle">This is how you appear to your team across Nexora.</p>
            <div className="form-row">
              <div className="form-group">
                <label className="form-label" htmlFor="first-name">First name</label>
                <input id="first-name" className="form-input" value={names.first_name} maxLength={100}
                  onChange={(e) => setNames({ ...names, first_name: e.target.value })} />
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="last-name">Last name</label>
                <input id="last-name" className="form-input" value={names.last_name} maxLength={100}
                  onChange={(e) => setNames({ ...names, last_name: e.target.value })} />
              </div>
            </div>
            <div className="form-group" style={{ marginTop: 16 }}>
              <label className="form-label" htmlFor="email">Email</label>
              <input id="email" className="form-input" value={user.email} disabled />
              <span className="form-hint">Contact an admin to change your sign-in email.</span>
            </div>
            <div className="card-actions">
              <button type="button" className="btn btn-secondary btn-sm" disabled={!namesDirty || saving}
                onClick={() => setNames({ first_name: user.first_name ?? '', last_name: user.last_name ?? '' })}>
                Reset
              </button>
              <button type="submit" className="btn btn-primary btn-sm" disabled={!namesDirty || saving}>
                {saving ? <span className="spinner" /> : <><Save size={14} /> Save changes</>}
              </button>
            </div>
          </form>

          <form className="card" onSubmit={changePassword}>
            <h2 className="card-title">Password</h2>
            <p className="card-subtitle">Use at least 8 characters. You’ll stay signed in on this device.</p>
            <div className="form-group">
              <label className="form-label" htmlFor="current-password">Current password</label>
              <PasswordInput id="current-password" autoComplete="current-password" required
                value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
            </div>
            <div className="form-row" style={{ marginTop: 16 }}>
              <div className="form-group">
                <label className="form-label" htmlFor="new-password">New password</label>
                <PasswordInput id="new-password" autoComplete="new-password" required minLength={8}
                  value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="confirm-password">Confirm new password</label>
                <PasswordInput id="confirm-password" autoComplete="new-password" required minLength={8}
                  value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} />
              </div>
            </div>
            <div className="card-actions">
              <button type="submit" className="btn btn-primary btn-sm" disabled={changingPw}>
                {changingPw ? <span className="spinner" /> : <><KeyRound size={14} /> Update password</>}
              </button>
            </div>
          </form>
        </div>

        <div className="card">
          <h2 className="card-title">Account details</h2>
          <p className="card-subtitle">Read-only information about your account.</p>
          <dl className="detail-list">
            <div className="detail-row"><dt>Role</dt><dd>{user.is_superuser ? 'Administrator' : 'Member'}</dd></div>
            <div className="detail-row"><dt>Organization</dt><dd>{orgName}</dd></div>
            <div className="detail-row"><dt>Status</dt><dd><span className="badge badge-success">Active</span></dd></div>
            <div className="detail-row"><dt>Member since</dt><dd>{memberSince}</dd></div>
            <div className="detail-row"><dt>User ID</dt><dd style={{ fontFamily: 'ui-monospace, monospace', fontSize: 11.5 }}>{user.id}</dd></div>
          </dl>
        </div>
      </div>
    </div>
  );
}
