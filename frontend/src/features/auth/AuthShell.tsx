import React from 'react';
import { Sparkles, LayoutGrid, ShieldCheck } from 'lucide-react';

const features = [
  { icon: LayoutGrid, title: 'Every function, one workspace', text: 'CRM, projects, finance, HR, support and docs share one data model.' },
  { icon: Sparkles, title: 'AI copilot built in', text: 'Summarize documents, draft campaigns and query your pipeline.' },
  { icon: ShieldCheck, title: 'Multi-tenant by design', text: 'Each organization’s data is isolated and access-controlled.' },
];

/** Split-screen frame shared by the login and register pages. */
export default function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="auth-page">
      <section className="auth-brand" aria-hidden="true">
        <div className="auth-logo">
          <div className="sidebar-logo-icon">N</div>
          <span className="sidebar-logo-text">Nexora</span>
        </div>

        <div>
          <h2 className="auth-brand-headline">
            The operating system for <span>ambitious startups</span>.
          </h2>
          <p className="auth-brand-sub">Run sales, delivery, money and people from a single, AI-assisted workspace.</p>
          <div className="auth-features">
            {features.map((f) => (
              <div className="auth-feature" key={f.title}>
                <div className="auth-feature-icon">
                  <f.icon size={16} />
                </div>
                <div>
                  <strong>{f.title}</strong>
                  {f.text}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="auth-brand-foot">© {new Date().getFullYear()} Nexora</div>
      </section>

      <section className="auth-panel">
        <div className="auth-card">
          <div className="auth-logo">
            <div className="sidebar-logo-icon">N</div>
            <span className="sidebar-logo-text">Nexora</span>
          </div>
          {children}
        </div>
      </section>
    </div>
  );
}
