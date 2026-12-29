import React, { useState } from 'react';
import {
  Activity,
  BarChart3,
  BookOpen,
  Briefcase,
  Building2,
  CheckSquare,
  ClipboardList,
  Cpu,
  FileSearch,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Plus,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Upload,
  Users,
  Wrench,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { Badge } from './UI';

export type PageId =
  | 'dashboard'
  | 'projects'
  | 'jobs'
  | 'candidates'
  | 'upload'
  | 'candidate-profile'
  | 'assessments'
  | 'knowledge'
  | 'search'
  | 'workflows'
  | 'mcp'
  | 'approvals'
  | 'evaluations'
  | 'monitoring'
  | 'audit'
  | 'settings';

const NAV_GROUPS: Array<{
  label: string;
  items: Array<{ id: PageId; label: string; icon: any; badgeKey?: 'approvals' }>;
}> = [
  {
    label: 'Overview',
    items: [{ id: 'dashboard', label: 'Organisation Dashboard', icon: LayoutDashboard }],
  },
  {
    label: 'Recruitment',
    items: [
      { id: 'projects', label: 'Recruitment Projects', icon: FolderKanban },
      { id: 'jobs', label: 'Job Descriptions', icon: Briefcase },
      { id: 'candidates', label: 'Candidate Pipeline', icon: Users },
      { id: 'upload', label: 'Resume Upload', icon: Upload },
    ],
  },
  {
    label: 'AI Intelligence',
    items: [
      { id: 'assessments', label: 'AI Assessment Reports', icon: ClipboardList },
      { id: 'knowledge', label: 'Knowledge Base', icon: BookOpen },
      { id: 'search', label: 'Semantic Search & RAG', icon: FileSearch },
      { id: 'workflows', label: 'Agent Execution Monitor', icon: Cpu },
    ],
  },
  {
    label: 'Governance & Ops',
    items: [
      { id: 'approvals', label: 'Approval Centre', icon: CheckSquare, badgeKey: 'approvals' },
      { id: 'mcp', label: 'MCP Tools & Integrations', icon: Wrench },
      { id: 'evaluations', label: 'Evaluation Dashboard', icon: BarChart3 },
      { id: 'monitoring', label: 'Usage & Cost Monitoring', icon: Activity },
      { id: 'audit', label: 'Audit Logs', icon: ShieldCheck },
      { id: 'settings', label: 'Settings', icon: Settings },
    ],
  },
];

export function Layout({
  activePage,
  onNavigate,
  pendingApprovals = 0,
  llmMode = 'unconfigured',
  children,
}: {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  pendingApprovals?: number;
  llmMode?: string;
  children: React.ReactNode;
}) {
  const { user, organisations, switchOrg, createOrg, logout } = useAuth();
  const [showNewOrg, setShowNewOrg] = useState(false);
  const [newOrgName, setNewOrgName] = useState('');
  const [newOrgIndustry, setNewOrgIndustry] = useState('Technology');

  const handleCreateOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newOrgName.trim()) return;
    await createOrg(newOrgName.trim(), newOrgIndustry.trim());
    setNewOrgName('');
    setShowNewOrg(false);
    onNavigate('dashboard');
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-mark">IQ</div>
          <div style={{ minWidth: 0 }}>
            <div style={{ color: '#fff', fontWeight: 800, fontSize: 15, letterSpacing: '-0.02em' }}>
              TalentIQ
            </div>
            <div style={{ fontSize: 11, color: '#94a3b8' }}>Recruitment Intelligence</div>
          </div>
        </div>

        <div style={{ flex: 1, paddingBottom: 14 }}>
          {NAV_GROUPS.map((group) => (
            <div key={group.label} className="nav-group">
              <div className="nav-group-label">{group.label}</div>
              {group.items.map((item) => {
                const Icon = item.icon;
                const isActive =
                  activePage === item.id ||
                  (item.id === 'candidates' && activePage === 'candidate-profile');
                return (
                  <button
                    key={item.id}
                    className={`nav-item ${isActive ? 'active' : ''}`}
                    onClick={() => onNavigate(item.id)}
                  >
                    <span className="nav-item-left">
                      <Icon size={16} strokeWidth={2} />
                      <span>{item.label}</span>
                    </span>
                    {item.badgeKey === 'approvals' && pendingApprovals > 0 && (
                      <span className="nav-badge amber">{pendingApprovals}</span>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </div>

        <div style={{ padding: 14, borderTop: '1px solid rgba(255,255,255,0.08)' }}>
          <div style={{ fontSize: 12, color: '#e2e8f0', fontWeight: 600 }}>{user?.full_name}</div>
          <div style={{ fontSize: 11, color: '#94a3b8', marginBottom: 8 }}>{user?.role_label}</div>
          <button
            className="nav-item"
            style={{ color: '#fca5a5', padding: '6px 8px' }}
            onClick={logout}
          >
            <span className="nav-item-left">
              <LogOut size={14} />
              <span>Sign out</span>
            </span>
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="row">
            <Building2 size={16} color="#0f2042" />
            <select
              className="select"
              style={{ width: 'auto', minWidth: 200, padding: '6px 10px', fontWeight: 600 }}
              value={user?.org_id || ''}
              onChange={(e) => {
                if (e.target.value === '__new__') {
                  setShowNewOrg(true);
                } else {
                  switchOrg(e.target.value).then(() => onNavigate('dashboard'));
                }
              }}
            >
              {organisations.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name} ({o.role_label})
                </option>
              ))}
              <option value="__new__">+ Create New Organisation…</option>
            </select>
            <button
              className="btn btn-ghost btn-sm"
              title="Create organisation"
              onClick={() => setShowNewOrg(true)}
            >
              <Plus size={14} /> New Org
            </button>
          </div>

          <div className="row">
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate('search')}
            >
              <Search size={14} /> Quick Search
            </button>
            <Badge variant={llmMode === 'unconfigured' ? 'amber' : 'green'}>
              <Sparkles size={11} />
              {llmMode === 'unconfigured'
                ? 'Evidence Engine (No LLM Key)'
                : `Live LLM: ${llmMode.replace(/_/g, ' ')}`}
            </Badge>
            <Badge variant="navy">{user?.role_label}</Badge>
          </div>
        </header>

        <main className="content-wrap">{children}</main>
      </div>

      {showNewOrg && (
        <div className="modal-overlay" onClick={() => setShowNewOrg(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <h3 className="card-title">Create New Organisation</h3>
              <button className="btn btn-ghost btn-sm" onClick={() => setShowNewOrg(false)}>
                Close
              </button>
            </div>
            <form className="card-body" onSubmit={handleCreateOrg}>
              <div className="field">
                <label className="label">Organisation Name</label>
                <input
                  className="input"
                  required
                  value={newOrgName}
                  onChange={(e) => setNewOrgName(e.target.value)}
                  placeholder="e.g., Horizon Robotics Talent"
                />
              </div>
              <div className="field">
                <label className="label">Industry</label>
                <input
                  className="input"
                  value={newOrgIndustry}
                  onChange={(e) => setNewOrgIndustry(e.target.value)}
                />
              </div>
              <div className="row" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowNewOrg(false)}>
                  Cancel
                </button>
                <button type="submit" className="btn btn-primary">
                  Create &amp; Switch
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
