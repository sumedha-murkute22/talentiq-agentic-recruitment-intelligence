import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Check, Play, RefreshCw, ShieldCheck, Wrench, X } from 'lucide-react';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { Badge, Banner, EmptyState, LoadingState, PageHeader, StatusBadge, formatDate, pct } from '../components/UI';

export function ApprovalsPage({ onChanged }: { onChanged?: () => void }) {
  const { hasPerm } = useAuth();
  const [items, setItems] = useState<any[]>([]);
  const [selected, setSelected] = useState<any>(null);
  const [edited, setEdited] = useState('');
  const [comment, setComment] = useState('');
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    api.get('/api/approvals').then((r) => {
      setItems(r.items || []);
      if (r.items?.length) {
        const first = r.items.find((x: any) => x.status === 'pending') || r.items[0];
        setSelected(first);
        setEdited(first.proposed_content || '');
      }
    }).finally(() => setLoading(false));
  };
  useEffect(load, []);

  const decide = async (decision: 'approve' | 'reject' | 'request_revision') => {
    if (!selected) return;
    setError('');
    try {
      const res = await api.post(`/api/approvals/${selected.id}/decide`, {
        decision,
        comment,
        edited_content: edited,
        resume_workflow: true,
      });
      setMsg(`Action marked '${res.status}'. Linked workflow status: ${res.workflow_status || 'updated'}.`);
      setComment('');
      load();
      onChanged?.();
    } catch (err: any) {
      setError(err.message);
    }
  };

  if (loading) return <LoadingState />;

  return (
    <div>
      <PageHeader
        title="Human Approval Centre"
        subtitle="Explicit human review is backend-enforced before outreach, ATS exports, or sensitive external actions execute."
      />
      {msg && <Banner type="success">{msg}</Banner>}
      {error && <Banner type="error">{error}</Banner>}

      <div className="grid-2" style={{ gridTemplateColumns: '360px 1fr' }}>
        <div className="card">
          <div className="card-header"><h3 className="card-title">Queue ({items.length})</h3></div>
          <div className="card-body stack" style={{ gap: 8 }}>
            {items.map((r) => (
              <button
                key={r.id}
                onClick={() => { setSelected(r); setEdited(r.proposed_content || ''); }}
                style={{
                  textAlign: 'left', padding: 12, borderRadius: 8, cursor: 'pointer', fontFamily: 'inherit',
                  border: selected?.id === r.id ? '2px solid #2563eb' : '1px solid #e2e8f0',
                  background: selected?.id === r.id ? '#eff6ff' : '#fff',
                }}
              >
                <div style={{ fontWeight: 700, fontSize: 13 }}>{r.title}</div>
                <div className="row-between" style={{ marginTop: 6 }}>
                  <Badge variant="navy">{r.action_type}</Badge>
                  <StatusBadge status={r.status} />
                </div>
              </button>
            ))}
            {!items.length && <div className="muted">Approval queue is empty.</div>}
          </div>
        </div>

        <div className="card">
          {!selected ? (
            <EmptyState title="No request selected" description="Select an item on the left to review and approve." />
          ) : (
            <>
              <div className="card-header">
                <div>
                  <h3 className="card-title">{selected.title}</h3>
                  <div className="muted" style={{ fontSize: 12 }}>
                    Candidate: {selected.candidate_name || '—'} · Created: {formatDate(selected.created_at)}
                  </div>
                </div>
                <StatusBadge status={selected.status} />
              </div>
              <div className="card-body stack">
                <div className="field">
                  <label className="label">Proposed AI-Generated Content (editable before approval)</label>
                  <textarea
                    className="textarea"
                    style={{ minHeight: 160 }}
                    value={edited}
                    onChange={(e) => setEdited(e.target.value)}
                    disabled={!hasPerm('approvals:decide')}
                  />
                </div>
                <div className="field">
                  <label className="label">Reviewer Comment</label>
                  <input
                    className="input"
                    value={comment}
                    onChange={(e) => setComment(e.target.value)}
                    placeholder="Add decision rationale or revision notes…"
                    disabled={!hasPerm('approvals:decide')}
                  />
                </div>
                {hasPerm('approvals:decide') ? (
                  <div className="row">
                    <button className="btn btn-success" onClick={() => decide('approve')}>
                      <Check size={14} /> Approve &amp; Resume Workflow
                    </button>
                    <button className="btn btn-secondary" onClick={() => decide('request_revision')}>
                      Request Revision
                    </button>
                    <button className="btn btn-danger" onClick={() => decide('reject')}>
                      <X size={14} /> Reject
                    </button>
                  </div>
                ) : (
                  <Banner type="info">Your role has read-only access to the Approval Centre.</Banner>
                )}

                {selected.revision_history?.length > 0 && (
                  <div style={{ marginTop: 10 }}>
                    <div className="label" style={{ marginBottom: 6 }}>Revision &amp; Audit History</div>
                    <div className="stack" style={{ gap: 6 }}>
                      {selected.revision_history.map((h: any, i: number) => (
                        <div key={i} style={{ padding: 9, background: '#f8fafc', borderRadius: 6, fontSize: 12.5 }}>
                          <strong>{h.actor}</strong> · <StatusBadge status={h.event} /> ·{' '}
                          <span className="muted">{formatDate(h.timestamp)}</span>
                          <div className="muted" style={{ marginTop: 3 }}>{h.note}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export function MCPIntegrationsPage() {
  const [tools, setTools] = useState<any[]>([]);
  const [logs, setLogs] = useState<any[]>([]);
  const [integrations, setIntegrations] = useState<any[]>([]);
  const [selectedTool, setSelectedTool] = useState('search_candidates');
  const [argsJson, setArgsJson] = useState('{"query": "Python", "limit": 5}');
  const [output, setOutput] = useState<any>(null);
  const [error, setError] = useState('');
  const [running, setRunning] = useState(false);

  const load = () => {
    Promise.all([api.get('/api/mcp/tools'), api.get('/api/mcp/logs'), api.get('/api/integrations')])
      .then(([t, l, i]) => {
        setTools(t.tools || []);
        setLogs(l.items || []);
        setIntegrations(i.items || []);
      });
  };
  useEffect(load, []);

  const invoke = async () => {
    setError('');
    setRunning(true);
    try {
      const parsedArgs = JSON.parse(argsJson || '{}');
      const res = await api.post('/api/mcp/invoke', { tool_name: selectedTool, arguments: parsedArgs });
      setOutput(res);
      load();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  const pullJobs = async (id: string) => {
    const res = await api.post('/api/integrations/sync', { integration_id: id, direction: 'pull_jobs' });
    setOutput(res);
    load();
  };

  return (
    <div>
      <PageHeader
        title="MCP Tools & External Integrations"
        subtitle="Real official Python MCP SDK server discovery & invocation (10 tenant-isolated tools) plus extensible ATS/CRM adapters."
      />
      {error && <Banner type="error">{error}</Banner>}

      <div className="grid-2" style={{ marginBottom: 18 }}>
        <div className="card">
          <div className="card-header">
            <div className="row"><Wrench size={16} color="#0f2042" /><h3 className="card-title">Discovered MCP Tools ({tools.length})</h3></div>
            <Badge variant="green">Official MCP SDK</Badge>
          </div>
          <div className="card-body stack" style={{ gap: 8, maxHeight: 420, overflowY: 'auto' }}>
            {tools.map((t) => (
              <button
                key={t.name}
                onClick={() => {
                  setSelectedTool(t.name);
                  const defaults: Record<string, string> = {
                    search_candidates: '{"query": "Python", "limit": 5}',
                    search_jobs: '{"status": "open", "limit": 5}',
                    search_knowledge_base: '{"query": "human approval policy", "top_k": 3}',
                    get_recruitment_project_status: '{}',
                  };
                  setArgsJson(defaults[t.name] || '{}');
                }}
                style={{
                  textAlign: 'left', padding: 10, borderRadius: 8, cursor: 'pointer', fontFamily: 'inherit',
                  border: selectedTool === t.name ? '2px solid #2563eb' : '1px solid #e2e8f0',
                  background: selectedTool === t.name ? '#eff6ff' : '#fff',
                }}
              >
                <div className="mono" style={{ fontWeight: 700, color: '#0f2042' }}>{t.name}</div>
                <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>{t.description}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="card-header"><h3 className="card-title">Invoke MCP Tool</h3></div>
          <div className="card-body stack">
            <div className="field">
              <label className="label">Selected Tool</label>
              <input className="input mono" value={selectedTool} readOnly />
            </div>
            <div className="field">
              <label className="label">JSON Arguments (org_id &amp; JWT auto-injected server-side)</label>
              <textarea className="textarea mono" style={{ minHeight: 90 }} value={argsJson} onChange={(e) => setArgsJson(e.target.value)} />
            </div>
            <button className="btn btn-primary" disabled={running} onClick={invoke}>
              <Play size={14} /> {running ? 'Invoking MCP Tool…' : 'Execute via MCP Server'}
            </button>
            {output && (
              <pre className="code-box">{JSON.stringify(output, null, 2)}</pre>
            )}
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header"><h3 className="card-title">External ATS / CRM Adapters</h3></div>
          <div className="card-body stack">
            {integrations.map((i) => (
              <div key={i.id} className="row-between" style={{ padding: 12, borderRadius: 8, border: '1px solid #e2e8f0' }}>
                <div>
                  <div style={{ fontWeight: 700 }}>{i.name}</div>
                  <div className="muted" style={{ fontSize: 12 }}>Provider: {i.provider} · Syncs: {i.sync_count}</div>
                </div>
                <div className="row">
                  <StatusBadge status={i.status} />
                  {i.provider === 'mock_ats' && (
                    <button className="btn btn-secondary btn-sm" onClick={() => pullJobs(i.id)}>
                      <RefreshCw size={13} /> Pull Reqs
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="card-header"><h3 className="card-title">Recent MCP Execution Logs</h3></div>
          <div className="table-wrap">
            <table className="data-table">
              <thead><tr><th>Tool</th><th>Status</th><th>Latency</th><th>Time</th></tr></thead>
              <tbody>
                {logs.slice(0, 8).map((l) => (
                  <tr key={l.id}>
                    <td className="mono">{l.tool_name}</td>
                    <td><StatusBadge status={l.status} /></td>
                    <td>{l.latency_ms} ms</td>
                    <td className="muted">{formatDate(l.created_at)}</td>
                  </tr>
                ))}
                {!logs.length && <tr><td colSpan={4} className="empty-state">Invoke a tool to see live logs.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}

export function EvaluationsPage() {
  const { hasPerm } = useAuth();
  const [data, setData] = useState<any>({ datasets: [], results: [] });
  const [running, setRunning] = useState(false);
  const [msg, setMsg] = useState('');

  const load = () => api.get('/api/evaluations').then(setData);
  useEffect(() => { load(); }, []);

  const runEval = async () => {
    setRunning(true);
    try {
      const res = await api.post('/api/evaluations/run', { run_label: `Manual Run ${new Date().toLocaleTimeString()}` });
      setMsg(`Evaluation completed: ${res.metrics.passed_cases}/${res.metrics.total_cases} cases passed (${pct(res.metrics.pass_rate)}).`);
      load();
    } finally {
      setRunning(false);
    }
  };

  const latest = data.results?.[0];
  const chartData = latest
    ? [
        { metric: 'Precision', score: Math.round((latest.metrics.retrieval_precision || 0) * 100) },
        { metric: 'Recall', score: Math.round((latest.metrics.retrieval_recall || 0) * 100) },
        { metric: 'Relevance', score: Math.round((latest.metrics.answer_relevance || 0) * 100) },
        { metric: 'Faithfulness', score: Math.round((latest.metrics.faithfulness || 0) * 100) },
        { metric: 'Citations', score: Math.round((latest.metrics.citation_correctness || 0) * 100) },
        { metric: 'Skill F1', score: Math.round((latest.metrics.skill_extraction_accuracy || 0) * 100) },
        { metric: 'Consistency', score: Math.round((latest.metrics.assessment_consistency || 0) * 100) },
      ]
    : [];

  return (
    <div>
      <PageHeader
        title="Evaluation Dashboard"
        subtitle="Reproducible synthetic benchmarks measuring retrieval precision/recall, faithfulness, citation validity, skill F1, and consistency."
        actions={
          hasPerm('evals:run') && (
            <button className="btn btn-primary" disabled={running} onClick={runEval}>
              <Play size={14} /> {running ? 'Running Benchmark…' : 'Run Evaluation Suite'}
            </button>
          )
        }
      />
      {msg && <Banner type="success">{msg}</Banner>}

      {latest && (
        <div className="grid-2" style={{ marginBottom: 18 }}>
          <div className="card">
            <div className="card-header"><h3 className="card-title">Latest Benchmark Scores (%)</h3></div>
            <div className="card-body" style={{ height: 270 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="metric" tick={{ fontSize: 11.5 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11.5 }} />
                  <Tooltip />
                  <Bar dataKey="score" fill="#0f2042" radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="card">
            <div className="card-header"><h3 className="card-title">Case-Level Results ({latest.run_label})</h3></div>
            <div className="table-wrap">
              <table className="data-table">
                <thead><tr><th>Case ID</th><th>Type</th><th>Result</th><th>Latency</th></tr></thead>
                <tbody>
                  {(latest.case_results || []).map((c: any) => (
                    <tr key={c.case_id}>
                      <td className="mono">{c.case_id}</td>
                      <td>{c.type}</td>
                      <td><Badge variant={c.passed ? 'green' : 'red'}>{c.passed ? 'PASS' : 'FAIL'}</Badge></td>
                      <td>{c.latency_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-header"><h3 className="card-title">Evaluation Run History</h3></div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>Run Label</th><th>Model</th><th>Pass Rate</th><th>Skill F1</th><th>Citations</th><th>Latency</th><th>Run At</th></tr></thead>
            <tbody>
              {(data.results || []).map((r: any) => (
                <tr key={r.id}>
                  <td><strong>{r.run_label}</strong></td>
                  <td className="mono">{r.model_name}</td>
                  <td><Badge variant="blue">{pct(r.metrics?.pass_rate)}</Badge></td>
                  <td>{pct(r.metrics?.skill_extraction_accuracy)}</td>
                  <td>{pct(r.metrics?.citation_correctness)}</td>
                  <td>{r.total_latency_ms} ms</td>
                  <td className="muted">{formatDate(r.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function MonitoringPage() {
  const [data, setData] = useState<any>(null);
  useEffect(() => { api.get('/api/monitoring/usage').then(setData); }, []);
  if (!data) return <LoadingState />;

  return (
    <div>
      <PageHeader
        title="Usage & Cost Monitoring"
        subtitle="Real-time LLM request telemetry, token consumption, estimated API costs, latency, and MCP invocations."
      />
      <div className="grid-4" style={{ marginBottom: 18 }}>
        <div className="kpi-card"><div className="kpi-label">LLM Requests</div><div className="kpi-value">{data.summary.total_llm_requests}</div></div>
        <div className="kpi-card"><div className="kpi-label">Total Tokens</div><div className="kpi-value">{data.summary.total_tokens}</div></div>
        <div className="kpi-card"><div className="kpi-label">Est. Cost (USD)</div><div className="kpi-value">${data.summary.total_cost_usd.toFixed(4)}</div></div>
        <div className="kpi-card"><div className="kpi-label">Avg Latency</div><div className="kpi-value">{data.summary.avg_latency_ms} ms</div></div>
      </div>

      <Banner type={data.llm_status.mode === 'unconfigured' ? 'warn' : 'success'}>
        <strong>LLM Routing Mode:</strong> {data.llm_status.mode} — {data.llm_status.note}
      </Banner>

      <div className="card">
        <div className="card-header"><h3 className="card-title">Recent LLM / Evidence Engine Requests</h3></div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>Task</th><th>Provider</th><th>Model</th><th>Status</th><th>Tokens</th><th>Cost</th><th>Latency</th><th>Time</th></tr></thead>
            <tbody>
              {(data.recent_llm_requests || []).map((l: any) => (
                <tr key={l.id}>
                  <td className="mono">{l.task_name}</td>
                  <td>{l.provider}</td>
                  <td className="mono">{l.model_name}</td>
                  <td><StatusBadge status={l.status} /></td>
                  <td>{l.total_tokens}</td>
                  <td>${Number(l.estimated_cost_usd || 0).toFixed(5)}</td>
                  <td>{l.latency_ms} ms</td>
                  <td className="muted">{formatDate(l.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function AuditLogsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [filter, setFilter] = useState('');
  const [error, setError] = useState('');

  const load = () => {
    const p = filter ? `?action=${encodeURIComponent(filter)}` : '';
    api.get(`/api/audit-logs${p}`).then((r) => setItems(r.items || [])).catch((e) => setError(e.message));
  };
  useEffect(load, []);

  return (
    <div>
      <PageHeader
        title="Audit Logs"
        subtitle="Immutable tenant-isolated record of authentication, uploads, workflows, approvals, and governance actions (secrets redacted)."
      />
      {error && <Banner type="error">{error}</Banner>}
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-body row">
          <input className="input" style={{ flex: 1 }} placeholder="Filter by action (e.g., approval, resume, login)…" value={filter} onChange={(e) => setFilter(e.target.value)} />
          <button className="btn btn-navy" onClick={load}><ShieldCheck size={14} /> Filter</button>
        </div>
      </div>
      <div className="card">
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>Timestamp</th><th>Actor</th><th>Action</th><th>Resource</th><th>Status</th><th>Details</th></tr></thead>
            <tbody>
              {items.map((l) => (
                <tr key={l.id}>
                  <td className="muted">{formatDate(l.created_at)}</td>
                  <td>{l.actor_email}</td>
                  <td className="mono">{l.action}</td>
                  <td>{l.resource_type}</td>
                  <td><StatusBadge status={l.status} /></td>
                  <td className="mono muted" style={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                    {JSON.stringify(l.details)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

export function SettingsPage() {
  const [settings, setSettings] = useState<any>(null);
  const [members, setMembers] = useState<any[]>([]);
  const [name, setName] = useState('');
  const [retention, setRetention] = useState(365);
  const [msg, setMsg] = useState('');
  const { hasPerm } = useAuth();

  useEffect(() => {
    Promise.all([api.get('/api/settings'), api.get('/api/auth/members')]).then(([s, m]) => {
      setSettings(s);
      setName(s.organisation.name);
      setRetention(s.organisation.data_retention_days);
      setMembers(m.members || []);
    });
  }, []);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.put('/api/settings', { name, data_retention_days: Number(retention) });
    setMsg('Organisation settings saved.');
  };

  if (!settings) return <LoadingState />;

  return (
    <div>
      <PageHeader title="Organisation & AI Settings" subtitle="Manage tenant retention policy, members/RBAC, LLM routing, and offline embedding configuration." />
      {msg && <Banner type="success">{msg}</Banner>}

      <div className="grid-2" style={{ marginBottom: 18 }}>
        <div className="card">
          <div className="card-header"><h3 className="card-title">Organisation Profile</h3></div>
          <form className="card-body" onSubmit={save}>
            <div className="field">
              <label className="label">Organisation Name</label>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} disabled={!hasPerm('settings:manage')} />
            </div>
            <div className="field">
              <label className="label">Candidate Data Retention (days)</label>
              <input className="input" type="number" min={30} max={3650} value={retention} onChange={(e) => setRetention(Number(e.target.value))} disabled={!hasPerm('settings:manage')} />
            </div>
            {hasPerm('settings:manage') && <button type="submit" className="btn btn-primary">Save Settings</button>}
          </form>
        </div>

        <div className="card">
          <div className="card-header"><h3 className="card-title">Runtime Architecture Status</h3></div>
          <div className="card-body stack" style={{ fontSize: 13 }}>
            <div className="row-between"><span>LLM Mode</span><Badge variant={settings.llm.mode === 'unconfigured' ? 'amber' : 'green'}>{settings.llm.mode}</Badge></div>
            <div className="row-between"><span>Emergent Universal Key</span><Badge variant={settings.llm.emergent_key_configured ? 'green' : 'slate'}>{settings.llm.emergent_key_configured ? 'Configured' : 'Unset'}</Badge></div>
            <div className="row-between"><span>Embedding Provider</span><Badge variant="blue">{settings.embeddings.provider} ({settings.embeddings.dimension}d)</Badge></div>
            <div className="row-between"><span>MCP Server</span><Badge variant="navy">{settings.mcp.server_name}</Badge></div>
            <div className="row-between"><span>Active Database</span><Badge variant="navy">{settings.database_dialect}</Badge></div>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header"><h3 className="card-title">Organisation Members &amp; Roles</h3></div>
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Joined</th></tr></thead>
            <tbody>
              {members.map((m) => (
                <tr key={m.id}>
                  <td><strong>{m.full_name}</strong></td>
                  <td>{m.email}</td>
                  <td><Badge variant="navy">{m.role_label}</Badge></td>
                  <td className="muted">{formatDate(m.joined_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
