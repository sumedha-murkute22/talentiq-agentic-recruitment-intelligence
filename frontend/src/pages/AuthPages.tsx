import React, { useState } from 'react';
import { CheckCircle2, Lock, ShieldCheck, Sparkles } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { Banner } from '../components/UI';

export function AuthScreen() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('admin@talentiq.demo');
  const [password, setPassword] = useState('TalentIQ!2026');
  const [fullName, setFullName] = useState('');
  const [orgName, setOrgName] = useState('');
  const [industry, setIndustry] = useState('Technology & AI');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(email, password);
      } else {
        await register({
          email,
          full_name: fullName,
          password,
          organisation_name: orgName,
          industry,
        });
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="auth-shell">
      <div className="auth-hero">
        <div style={{ position: 'relative', zIndex: 1 }}>
          <div className="row" style={{ gap: 12, marginBottom: 42 }}>
            <div className="brand-mark" style={{ width: 42, height: 42, fontSize: 16 }}>
              IQ
            </div>
            <div>
              <div style={{ fontSize: 20, fontWeight: 800, letterSpacing: '-0.02em' }}>TalentIQ</div>
              <div style={{ fontSize: 12, color: '#93c5fd' }}>
                Agentic AI Recruitment Intelligence
              </div>
            </div>
          </div>

          <h1
            style={{
              fontSize: 38,
              fontWeight: 800,
              lineHeight: 1.15,
              letterSpacing: '-0.03em',
              margin: '0 0 18px',
            }}
          >
            Evidence-based hiring intelligence with human control.
          </h1>
          <p style={{ fontSize: 15.5, color: '#cbd5e1', maxWidth: 480, lineHeight: 1.65 }}>
            Orchestrate job analysis, resume parsing, hybrid RAG citations, LangGraph multi-agent
            workflows, and MCP tool servers inside a secure, multi-tenant workspace.
          </p>

          <div className="stack" style={{ marginTop: 34, gap: 14 }}>
            {[
              '7-agent LangGraph pipeline with checkpointing & approval pauses',
              'Hybrid BM25 + offline semantic vector RAG with page-level citations',
              'Official Python MCP SDK server exposing 10 tenant-isolated tools',
              'Human Approval Centre enforcing zero autonomous rejections',
            ].map((item) => (
              <div key={item} className="row" style={{ gap: 10 }}>
                <CheckCircle2 size={18} color="#60a5fa" />
                <span style={{ fontSize: 14, color: '#e2e8f0' }}>{item}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="row" style={{ position: 'relative', zIndex: 1, color: '#94a3b8', fontSize: 12.5, gap: 18 }}>
          <span className="row" style={{ gap: 6 }}>
            <ShieldCheck size={14} color="#60a5fa" /> Multi-Tenant RBAC
          </span>
          <span className="row" style={{ gap: 6 }}>
            <Lock size={14} color="#60a5fa" /> Bcrypt + JWT Sessions
          </span>
          <span className="row" style={{ gap: 6 }}>
            <Sparkles size={14} color="#60a5fa" /> Decision-Support Only
          </span>
        </div>
      </div>

      <div className="auth-form-pane">
        <div className="auth-card">
          <div style={{ marginBottom: 22 }}>
            <h2 style={{ fontSize: 22, fontWeight: 800, margin: 0, color: '#0f2042' }}>
              {mode === 'login' ? 'Sign in to TalentIQ' : 'Create your workspace'}
            </h2>
            <p className="muted" style={{ margin: '5px 0 0', fontSize: 13 }}>
              {mode === 'login'
                ? 'Access your organisation’s recruitment intelligence dashboard.'
                : 'Register an administrator account and isolated organisation.'}
            </p>
          </div>

          <div className="tabs">
            <button
              className={`tab-btn ${mode === 'login' ? 'active' : ''}`}
              onClick={() => {
                setMode('login');
                setError('');
              }}
            >
              Sign In
            </button>
            <button
              className={`tab-btn ${mode === 'register' ? 'active' : ''}`}
              onClick={() => {
                setMode('register');
                setError('');
              }}
            >
              Register Organisation
            </button>
          </div>

          {error && <Banner type="error">{error}</Banner>}

          <form onSubmit={handleSubmit}>
            {mode === 'register' && (
              <>
                <div className="field">
                  <label className="label">Full Name</label>
                  <input
                    className="input"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Alex Morgan"
                  />
                </div>
                <div className="field">
                  <label className="label">Organisation Name</label>
                  <input
                    className="input"
                    required
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    placeholder="Northstar Talent Group"
                  />
                </div>
                <div className="field">
                  <label className="label">Industry</label>
                  <input
                    className="input"
                    value={industry}
                    onChange={(e) => setIndustry(e.target.value)}
                  />
                </div>
              </>
            )}

            <div className="field">
              <label className="label">Work Email</label>
              <input
                className="input"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@company.com"
              />
            </div>

            <div className="field">
              <label className="label">Password</label>
              <input
                className="input"
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
              />
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: '100%', padding: '10px 16px', marginTop: 4 }}
              disabled={submitting}
            >
              {submitting
                ? 'Please wait…'
                : mode === 'login'
                ? 'Sign In'
                : 'Create Organisation & Continue'}
            </button>
          </form>

          {mode === 'login' && (
            <div
              style={{
                marginTop: 20,
                padding: 12,
                borderRadius: 8,
                background: '#f8fafc',
                border: '1px solid #e2e8f0',
                fontSize: 12,
              }}
            >
              <div style={{ fontWeight: 700, color: '#0f2042', marginBottom: 4 }}>
                Demo Workspace Credentials (Synthetic Data)
              </div>
              <div className="mono" style={{ color: '#475569' }}>
                admin@talentiq.demo / TalentIQ!2026
              </div>
              <div className="row" style={{ marginTop: 8, gap: 6 }}>
                {[
                  ['Admin', 'admin@talentiq.demo'],
                  ['Manager', 'manager@talentiq.demo'],
                  ['Recruiter', 'recruiter@talentiq.demo'],
                  ['Reviewer', 'reviewer@talentiq.demo'],
                ].map(([label, em]) => (
                  <button
                    key={em}
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => {
                      setEmail(em);
                      setPassword('TalentIQ!2026');
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
