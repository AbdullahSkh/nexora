import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Users,
  FolderKanban,
  DollarSign,
  Contact,
  TrendingUp,
  CheckCircle,
  LifeBuoy,
  Sparkles,
  ArrowRight,
  Megaphone,
  FileText,
  Calendar,
  Plus,
  Target,
} from 'lucide-react';
import api, { getErrorMessage } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import { toast } from '../../components/Toast';

interface OverviewData {
  total_revenue: number;
  total_expenses: number;
  net_profit: number;
  active_projects: number;
  open_tasks: number;
  pipeline_value: number;
  open_deals_count: number;
  total_employees: number;
  open_tickets_count: number;
  active_campaigns_count: number;
  total_leads_count: number;
}

const modules = [
  { name: 'CRM', desc: 'Deals pipeline, contacts and customer companies', icon: Contact, path: '/crm', color: '#6366f1' },
  { name: 'Projects', desc: 'Sprints, Kanban task board and delivery tracking', icon: FolderKanban, path: '/projects', color: '#8b5cf6' },
  { name: 'Finance', desc: 'Invoices, expenses, budgets and payments', icon: DollarSign, path: '/finance', color: '#22d3a5' },
  { name: 'Marketing', desc: 'Campaigns, lead capture and lead scoring', icon: Megaphone, path: '/marketing', color: '#ec4899' },
  { name: 'Support', desc: 'Customer tickets, priorities and responses', icon: LifeBuoy, path: '/support', color: '#f05252' },
  { name: 'Meetings', desc: 'Schedule meetings, notes and action items', icon: Calendar, path: '/meetings', color: '#38bdf8' },
  { name: 'Documents', desc: 'Folders, rich documents and version history', icon: FileText, path: '/documents', color: '#a3e635' },
  { name: 'HR', desc: 'Employee directory, departments and leave', icon: Users, path: '/hr', color: '#f59e0b' },
];

const fmtCurrency = (val: number) =>
  new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(val);

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return 'Good morning';
  if (h < 18) return 'Good afternoon';
  return 'Good evening';
}

export default function DashboardPage() {
  const user = useAuthStore((s) => s.user);
  const [metrics, setMetrics] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get('/analytics/overview')
      .then(({ data }) => setMetrics(data))
      .catch((err) => toast.error(getErrorMessage(err, 'Could not load dashboard metrics')))
      .finally(() => setLoading(false));
  }, []);

  const stats = [
    { label: 'Pipeline value', sub: `${metrics?.open_deals_count ?? 0} open deals`, value: fmtCurrency(metrics?.pipeline_value ?? 0), icon: TrendingUp, color: '#6366f1', to: '/crm' },
    { label: 'Active projects', sub: `${metrics?.open_tasks ?? 0} open tasks`, value: metrics?.active_projects ?? 0, icon: FolderKanban, color: '#8b5cf6', to: '/projects' },
    { label: 'Marketing leads', sub: `${metrics?.active_campaigns_count ?? 0} active campaigns`, value: metrics?.total_leads_count ?? 0, icon: Target, color: '#ec4899', to: '/marketing' },
    { label: 'Open tickets', sub: 'Awaiting response', value: metrics?.open_tickets_count ?? 0, icon: LifeBuoy, color: '#f05252', to: '/support' },
    { label: 'Team members', sub: 'Employees on record', value: metrics?.total_employees ?? 0, icon: Users, color: '#f59e0b', to: '/hr' },
  ];

  const net = metrics?.net_profit ?? 0;

  return (
    <div>
      {/* Welcome */}
      <section className="welcome-banner">
        <div>
          <h1 className="welcome-title">
            {greeting()}
            {user?.first_name ? `, ${user.first_name}` : ''} 👋
          </h1>
          <p className="welcome-sub">Here’s what’s happening across your company today.</p>
        </div>
        <div className="welcome-actions">
          <button className="btn btn-secondary btn-sm" onClick={() => window.dispatchEvent(new Event('nexora:open-assistant'))}>
            <Sparkles size={14} /> Ask AI Copilot
          </button>
          <Link to="/projects" className="btn btn-primary btn-sm">
            <CheckCircle size={14} /> View tasks
          </Link>
        </div>
      </section>

      {/* P&L strip */}
      <div className="card finance-strip">
        <div>
          <div className="finance-strip-label">Revenue collected</div>
          <div className="finance-strip-value" style={{ color: 'var(--color-success)' }}>
            {loading ? <span className="skeleton" style={{ width: 110, height: 24 }} /> : fmtCurrency(metrics?.total_revenue ?? 0)}
          </div>
        </div>
        <div>
          <div className="finance-strip-label">Expenses</div>
          <div className="finance-strip-value">
            {loading ? <span className="skeleton" style={{ width: 110, height: 24 }} /> : fmtCurrency(metrics?.total_expenses ?? 0)}
          </div>
        </div>
        <div>
          <div className="finance-strip-label">Net profit</div>
          <div className="finance-strip-value" style={{ color: net < 0 ? 'var(--color-danger)' : 'var(--color-text)' }}>
            {loading ? <span className="skeleton" style={{ width: 110, height: 24 }} /> : fmtCurrency(net)}
          </div>
        </div>
      </div>

      {/* KPIs */}
      <div className="stats-grid">
        {stats.map((s) => (
          <Link key={s.label} to={s.to} className="stat-card card-interactive">
            <div className="stat-icon" style={{ background: `${s.color}1f`, color: s.color }}>
              <s.icon size={17} />
            </div>
            <div className="stat-value">
              {loading ? <span className="skeleton" style={{ width: 70, height: 28 }} /> : s.value}
            </div>
            <div className="stat-label">{s.label}</div>
            <div className="text-muted" style={{ fontSize: 11.5 }}>
              {loading ? <span className="skeleton" style={{ width: 90, height: 12 }} /> : s.sub}
            </div>
          </Link>
        ))}
      </div>

      {/* Modules */}
      <div className="section-title">
        <span>Workspace modules</span>
        <Link to="/team" className="btn btn-ghost btn-sm">
          <Plus size={13} /> Invite team
        </Link>
      </div>
      <div className="module-grid">
        {modules.map((m) => (
          <Link key={m.name} to={m.path} className="card module-card card-interactive">
            <div className="module-card-icon" style={{ background: `${m.color}1c`, color: m.color }}>
              <m.icon size={19} />
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div className="module-card-title">
                {m.name}
                <ArrowRight size={14} />
              </div>
              <div className="module-card-desc">{m.desc}</div>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
