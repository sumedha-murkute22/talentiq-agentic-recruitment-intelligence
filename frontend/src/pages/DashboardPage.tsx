import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowRight, CheckSquare, Cpu, FileSearch, Upload } from 'lucide-react';
import { api } from '../api/client';
import { PageId } from '../components/Layout';
import { Badge, Banner, LoadingState, PageHeader, StatusBadge, formatDate, pct } from '../components/UI';

const COLORS = ['#0f2042', '#2563eb', '#3b82f6', '#059669', '#d97706', '#64748b'];

export function DashboardPage({
  onNavigate,
  onSummaryLoaded,
}: {
  onNavigate: (page: PageId) => void;
  onSummaryLoaded?: (s: any) => void;
}) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    setLoading(true);
    api
      .get('/api/dashboard/summary')
      .then((res) => {
        setData(res);
        onSummaryLoaded?.(res);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState label="Loading organisation dashboard…" />;
  if (error) return <Banner type="error">{error}</Banner>;

  const k = data?.kpis || {};
  const pipelineData = Object.entries(data?.pipeline || {}).map(([name, value]) => ({
    name: name.replace(/_/g, ' '),
    value,
  }));
  const wfData = Object.entries(data?.workflow_status || {}).map(([name, value]) => ({
    name: name.replace(/_/g, ' '),
    value,
  }));
  const evalMetrics = data?.latest_evaluation?.metrics || null;

  return (
    <div>
      <PageHeader
        title="Organisation Dashboard"
        subtitle="Live recruitment pipeline, agent workflow telemetry, approvals, and evaluation summaries."
        actions={
          <>
            <button className="btn btn-secondary" onClick={() => onNavigate('search')}>
              <FileSearch size={15} /> RAG Search
            </button>
            <button className="btn btn-primary" onClick={() => onNavigate('upload')}>
              <Upload size={15} /> Upload Resume
            </button>
          </>
        }
      />

      {data?.ai_usage?.llm_mode === 'unconfigured' && (
        <Banner type="info">
          <strong>LLM Integration Status:</strong> Live API keys are currently unset. Set{' '}
          <span className="mono">EMERGENT_LLM_KEY</span>, <span className="mono">OPENAI_API_KEY</span>,
          or <span className="mono">ANTHROPIC_API_KEY</span> in <span className="mono">.env</span> to
          route requests to live GPT/Claude models. The transparent deterministic evidence engine is
          currently active with full offline embeddings &amp; RAG citations.
        </Banner>
      )}

      <div className="grid-kpi" style={{ marginBottom: 20 }}>
        <div className="kpi-card">
          <div className="kpi-label">Recruitment Projects</div>
          <div className="kpi-value">{k.total_projects ?? 0}</div>
          <div className="kpi-sub">Active tenant portfolios</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Total Candidates</div>
          <div className="kpi-value">{k.total_candidates ?? 0}</div>
          <div className="kpi-sub">{k.pending_assessments ?? 0} awaiting assessment</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Active Job Openings</div>
          <div className="kpi-value">{k.active_jobs ?? 0}</div>
          <div className="kpi-sub">Indexed in RAG engine</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Pending Approvals</div>
          <div className="kpi-value" style={{ color: k.pending_approvals > 0 ? '#d97706' : '#0f2042' }}>
            {k.pending_approvals ?? 0}
          </div>
          <div className="kpi-sub">Human-in-the-loop queue</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">AI Requests Logged</div>
          <div className="kpi-value">{data?.ai_usage?.total_requests ?? 0}</div>
          <div className="kpi-sub">
            {data?.ai_usage?.total_tokens ?? 0} tokens · ${Number(data?.ai_usage?.estimated_cost_usd || 0).toFixed(4)}
          </div>
        </div>
      </div>

      <div className="grid-2" style={{ marginBottom: 20 }}>
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Candidate Pipeline Breakdown</h3>
            <button className="btn btn-ghost btn-sm" onClick={() => onNavigate('candidates')}>
              View Pipeline <ArrowRight size={13} />
            </button>
          </div>
          <div className="card-body" style={{ height: 250 }}>
            {pipelineData.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={pipelineData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="value" fill="#2563eb" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="empty-state">No candidates in pipeline yet.</div>
            )}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Agent Workflow Status</h3>
            <button className="btn btn-ghost btn-sm" onClick={() => onNavigate('workflows')}>
              Monitor <ArrowRight size={13} />
            </button>
          </div>
          <div className="card-body" style={{ height: 250 }}>
            {wfData.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={wfData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={82} label>
                    {wfData.map((_, i) => (
                      <Cell key={i} fill={COLORS[i % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="empty-state">No workflows executed yet.</div>
            )}
          </div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Latest Evaluation Summary</h3>
            <button className="btn btn-ghost btn-sm" onClick={() => onNavigate('evaluations')}>
              Full Report <ArrowRight size={13} />
            </button>
          </div>
          <div className="card-body">
            {evalMetrics ? (
              <div className="grid-2" style={{ gap: 12 }}>
                {[
                  ['Pass Rate', evalMetrics.pass_rate],
                  ['Retrieval Precision', evalMetrics.retrieval_precision],
                  ['Retrieval Recall', evalMetrics.retrieval_recall],
                  ['Citation Correctness', evalMetrics.citation_correctness],
                  ['Skill Extraction F1', evalMetrics.skill_extraction_accuracy],
                  ['Faithfulness', evalMetrics.faithfulness],
                ].map(([label, val]) => (
                  <div
                    key={label as string}
                    style={{
                      padding: 12,
                      borderRadius: 8,
                      border: '1px solid #e2e8f0',
                      background: '#f8fafc',
                    }}
                  >
                    <div style={{ fontSize: 11.5, color: '#64748b', fontWeight: 600 }}>{label}</div>
                    <div style={{ fontSize: 20, fontWeight: 800, color: '#0f2042', marginTop: 2 }}>
                      {pct(val as number)}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="empty-state">
                Run your first evaluation benchmark in the Evaluation Dashboard.
              </div>
            )}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">Recent Governance &amp; Activity</h3>
            <button className="btn btn-ghost btn-sm" onClick={() => onNavigate('audit')}>
              Audit Logs <ArrowRight size={13} />
            </button>
          </div>
          <div className="card-body" style={{ padding: 0 }}>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Action</th>
                    <th>Resource</th>
                    <th>Status</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {(data?.recent_activity || []).map((item: any) => (
                    <tr key={item.id}>
                      <td className="mono">{item.action}</td>
                      <td>{item.resource_type}</td>
                      <td><StatusBadge status={item.status} /></td>
                      <td className="muted">{formatDate(item.created_at)}</td>
                    </tr>
                  ))}
                  {!data?.recent_activity?.length && (
                    <tr><td colSpan={4} className="empty-state">No recent events.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <div className="card" style={{ marginTop: 20 }}>
        <div className="card-body row-between">
          <div>
            <div style={{ fontWeight: 700, color: '#0f2042' }}>Quick Actions</div>
            <div className="muted" style={{ fontSize: 12.5 }}>
              Launch core recruitment workflows directly from your command centre.
            </div>
          </div>
          <div className="row">
            <button className="btn btn-navy btn-sm" onClick={() => onNavigate('workflows')}>
              <Cpu size={14} /> Run Agent Workflow
            </button>
            <button className="btn btn-secondary btn-sm" onClick={() => onNavigate('approvals')}>
              <CheckSquare size={14} /> Review Approvals ({k.pending_approvals ?? 0})
            </button>
            <Badge variant="navy">{k.knowledge_documents ?? 0} Indexed Docs</Badge>
          </div>
        </div>
      </div>
    </div>
  );
}
