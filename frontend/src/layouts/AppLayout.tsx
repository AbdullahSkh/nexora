import React, { useEffect, useState } from 'react';
import { useNavigate, useLocation, NavLink, Link } from 'react-router-dom';
import {
  LayoutDashboard,
  Users,
  Briefcase,
  FolderKanban,
  DollarSign,
  Contact,
  FileText,
  Calendar,
  LifeBuoy,
  Megaphone,
  LogOut,
  Menu,
  X,
  ChevronRight,
  UserCircle,
} from 'lucide-react';
import { useAuthStore } from '../stores/authStore';
import NotificationBell from '../components/NotificationBell';
import AiAssistant from '../components/AiAssistant';
import api from '../services/api';

type NavItem = { label: string; icon: typeof LayoutDashboard; to: string };

const navGroups: { label: string; items: NavItem[] }[] = [
  {
    label: 'Overview',
    items: [{ label: 'Dashboard', icon: LayoutDashboard, to: '/' }],
  },
  {
    label: 'Revenue',
    items: [
      { label: 'CRM', icon: Contact, to: '/crm' },
      { label: 'Marketing', icon: Megaphone, to: '/marketing' },
      { label: 'Support', icon: LifeBuoy, to: '/support' },
    ],
  },
  {
    label: 'Operations',
    items: [
      { label: 'Projects', icon: FolderKanban, to: '/projects' },
      { label: 'Meetings', icon: Calendar, to: '/meetings' },
      { label: 'Documents', icon: FileText, to: '/documents' },
      { label: 'Finance', icon: DollarSign, to: '/finance' },
    ],
  },
  {
    label: 'People',
    items: [
      { label: 'HR', icon: Users, to: '/hr' },
      { label: 'Team', icon: Briefcase, to: '/team' },
    ],
  },
];

const allItems = [
  ...navGroups.flatMap((g) => g.items.map((i) => ({ ...i, group: g.label }))),
  // Not in the sidebar nav, but needed for the breadcrumb
  { label: 'My profile', icon: UserCircle, to: '/profile', group: 'Account' },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, logout, fetchMe } = useAuthStore();
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  const [orgName, setOrgName] = useState<string | null>(null);

  useEffect(() => {
    if (!user) fetchMe();
    api
      .get('/organizations/me')
      .then(({ data }) => setOrgName(data.name))
      .catch(() => setOrgName(null));
  }, []);

  // Close the mobile drawer whenever the route changes
  useEffect(() => setMenuOpen(false), [location.pathname]);

  const current =
    allItems.find((i) => (i.to === '/' ? location.pathname === '/' : location.pathname.startsWith(i.to))) ??
    allItems[0];

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(' ') || user?.email || 'Loading…';
  const initials = `${user?.first_name?.[0] ?? ''}${user?.last_name?.[0] ?? ''}` || user?.email?.[0] || 'U';

  return (
    <div className="app-shell">
      <div className={`sidebar-backdrop${menuOpen ? ' open' : ''}`} onClick={() => setMenuOpen(false)} />

      <aside className={`sidebar${menuOpen ? ' open' : ''}`} aria-label="Main navigation">
        <div className="sidebar-logo">
          <div className="sidebar-logo-icon">N</div>
          <span className="sidebar-logo-text">Nexora</span>
          <button
            className="icon-btn topbar-menu"
            style={{ marginLeft: 'auto' }}
            onClick={() => setMenuOpen(false)}
            aria-label="Close menu"
          >
            <X size={18} />
          </button>
        </div>

        <nav className="sidebar-nav">
          {navGroups.map((group) => (
            <React.Fragment key={group.label}>
              <span className="sidebar-section-label">{group.label}</span>
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === '/'}
                  className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
                >
                  <item.icon size={16} />
                  {item.label}
                </NavLink>
              ))}
            </React.Fragment>
          ))}
        </nav>

        <div className={`sidebar-user${location.pathname === '/profile' ? ' active' : ''}`}>
          <Link to="/profile" className="sidebar-user-link" title="View your profile">
            <div className="avatar">{initials}</div>
            <div className="sidebar-user-info">
              <div className="sidebar-user-name">{fullName}</div>
              <div className="sidebar-user-role">{user?.is_superuser ? 'Admin' : 'Member'} · View profile</div>
            </div>
          </Link>
          <button className="icon-btn" onClick={handleLogout} title="Sign out" aria-label="Sign out">
            <LogOut size={15} />
          </button>
        </div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <button className="icon-btn topbar-menu" onClick={() => setMenuOpen(true)} aria-label="Open menu">
            <Menu size={18} />
          </button>
          <div className="breadcrumb">
            <span>{current.group}</span>
            <ChevronRight size={14} className="breadcrumb-sep" />
            <strong>{current.label}</strong>
          </div>
          <div className="topbar-actions">
            {orgName && <span className="topbar-org">{orgName}</span>}
            <NotificationBell />
            <Link to="/profile" className="topbar-avatar" title="My profile" aria-label="My profile">
              <div className="avatar" style={{ width: 28, height: 28, fontSize: 11 }}>{initials}</div>
            </Link>
          </div>
        </header>

        <main className="main-content">
          <div className="page-container" key={location.pathname}>
            {children}
          </div>
        </main>
      </div>

      {/* Rendered outside .page-container so its fixed positioning isn't affected by the page transition */}
      <AiAssistant />
    </div>
  );
}
