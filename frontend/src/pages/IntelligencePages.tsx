import React, { useEffect, useState } from 'react';
import { BookOpen, Cpu, FileSearch, Play, Plus, Send, ShieldAlert } from 'lucide-react';
import { api } from '../api/client';
import { Badge, Banner, EmptyState, LoadingState, PageHeader, StatusBadge, formatDate, pct } from '../components/UI';

export function AssessmentsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [selected, setSelected] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get('/api/assessments').then((r) => {
      setItems(r.items || []);
      if (r.items?.length) {
        api.get(`/api/assessments/${r.items[0].id}`).then(setSelected);
      }
    }).finally(() => setLoading(false));
  }, []);

  const openDetail = (id: string) => {
    api.get(`/api/assessments/${id}`).then(setSelected);
  };

  if (loading) return <LoadingState />;

  return (
    <div>
      <PageHeader
        title="AI Assessment Reports"
        subtitle="Criterion-by-criterion decision-support evaluations grounded in cited source documents. Human review required for all hiring decisions."
      />
      <div className="grid-2" style={{ gridTemplateColumns: '340px 1fr' }}>
        <div className="card">
          <div className="card-header"><h3 className="card-title">Reports ({items.length})</h3></div>
          <div className="card-body stack" style={{ gap: 8 }}>
            {items.map((a) => (
              <button
                key={a.id}
                onClick={() => openDetail(a.id)}
                style={{
                  textAlign: 'left',
                  padding: 12,
                  borderRadius: 8,
                  border: selected?.id === a.id ? '2px solid #2563eb' : '1px solid #e2e8f0',
                  background: selected?.id === a.id ? '#eff6ff' : '#fff',
                  cursor: 'pointer',
                  fontFamily: 'inherit',
                }}
              >
                <div style={{ fontWeight: 700, color: '#0f2042', fontSize: 13.5 }}>{a.candidate_name}</div>
                <div className="muted" style={{ fontSize: 12, margin: '2px 0 6px' }}>{a.job_title}</div>
                <div className="row-between">
                  <StatusBadge status={a.alignment_band} />
                  <span style={{ fontSize: 11.5, fontWeight: 700 }}>{pct(a.coverage_ratio)}</span>
                </div>
              </button>
            ))}
            {!items.length && <div className="muted">No assessment reports yet.</div>}
          </div>
        </div>

        <div>
          {!selected ? (
            <div className="card"><EmptyState title="Select a report" description="Choose an assessment from the left to inspect evidence, interview questions, and citations." /></div>
          ) : (
            <div className="stack" style={{ gap: 16 }}>
              <Banner type="info">
                <ShieldAlert size={14} style={{ display: 'inline', marginRight: 6 }} />
                {selected.disclaimer}
              </Banner>

              <div className="card">
                <div className="card-header">
                  <div>
                    <h3 className="card-title">{selected.candidate_name} — {selected.job_title}</h3>
                    <div className="muted" style={{ fontSize: 12 }}>Model: {selected.model_used} · Prompt {selected.prompt_version}</div>
                  </div>
                  <div className="row">
                    <StatusBadge status={selected.alignment_band} />
                    <Badge variant="navy">Evidence: {pct(selected.coverage_ratio)}</Badge>
                  </div>
                </div>
                <div className="card-body stack">
                  <p style={{ margin: 0, fontSize: 13.5 }}>{selected.executive_summary}</p>
                  <div className="grid-2">
                    <div>
                      <div className="label" style={{ color: '#059669' }}>Demonstrated Skills</div>
                      <div className="chip-list" style={{ marginTop: 6 }}>
                        {(selected.demonstrated_skills || []).map((s: string) => <Badge key={s} variant="green">{s}</Badge>)}
                      </div>
                    </div>
                    <div>
                      <div className="label" style={{ color: '#d97706' }}>Missing / Unverified Evidence</div>
                      <div className="chip-list" style={{ marginTop: 6 }}>
                        {[...(selected.missing_evidence || []), ...(selected.unverified_skills || [])].map((s: string) => (
                          <Badge key={s} variant="amber">{s}</Badge>
                        ))}
                        {!selected.missing_evidence?.length && !selected.unverified_skills?.length && (
                          <span className="muted" style={{ fontSize: 12 }}>All required skills evidenced.</span>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <div className="card">
                <div className="card-header"><h3 className="card-title">Criterion-by-Criterion Evidence Matrix</h3></div>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Criterion</th>
                        <th>Status</th>
                        <th>Source &amp; Quote</th>
                        <th>Rationale</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(selected.criteria_breakdown || []).map((c: any, idx: number) => (
                        <tr key={idx}>
                          <td style={{ fontWeight: 600 }}>{c.criterion}</td>
                          <td><StatusBadge status={c.status} /></td>
                          <td style={{ maxWidth: 280 }}>
                            {c.source_document ? (
                              <div>
                                <Badge variant="slate">{c.source_document} (p.{c.page_number})</Badge>
                                <div className="muted" style={{ fontSize: 11.5, marginTop: 4 }}>
                                  “{c.evidence_quote?.slice(0, 140)}”
                                </div>
                              </div>
                            ) : (
                              <span className="muted">No documentary quote</span>
                            )}
                          </td>
                          <td style={{ fontSize: 12.5 }}>{c.rationale}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {selected.interview_questions?.length > 0 && (
                <div className="card">
                  <div className="card-header"><h3 className="card-title">Generated Interview Guide ({selected.interview_questions.length} Questions)</h3></div>
                  <div className="card-body stack">
                    {selected.interview_questions.map((q: any, i: number) => (
                      <div key={i} style={{ padding: 12, borderRadius: 8, background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                        <div className="row" style={{ marginBottom: 4 }}>
                          <Badge variant="blue">{q.category.replace(/_/g, ' ')}</Badge>
                          <Badge variant="navy">{q.skill_focus}</Badge>
                        </div>
                        <div style={{ fontWeight: 600, fontSize: 13.5, marginBottom: 5 }}>{q.question}</div>
                        <div className="muted" style={{ fontSize: 12 }}>
                          <strong>Expected indicators:</strong> {(q.expected_answer_indicators || []).join(' • ')}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export function KnowledgeBasePage() {
  const [docs, setDocs] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ title: '', doc_type: 'policy', content: '' });
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const load = () => {
    setLoading(true);
    api.get('/api/knowledge/documents').then((r) => setDocs(r.items || [])).finally(() => setLoading(false));
  };
  useEffect(load, []);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      const res = await api.post('/api/knowledge/documents', form);
      setMsg(`Indexed '${res.title}' v${res.version} (${res.chunk_count} chunks).`);
      setShowAdd(false);
      setForm({ title: '', doc_type: 'policy', content: '' });
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title="Knowledge Base"
        subtitle="Versioned organisational policies, interview rubrics, job descriptions, and indexed resumes for RAG."
        actions={
          <button className="btn btn-primary" onClick={() => setShowAdd(true)}>
            <Plus size={15} /> Add Document
          </button>
        }
      />
      {msg && <Banner type="success">{msg}</Banner>}
      {error && <Banner type="error">{error}</Banner>}

      <div className="card">
        {loading ? <LoadingState /> : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Document Title</th>
                  <th>Type</th>
                  <th>Version</th>
                  <th>Chunks</th>
                  <th>Security</th>
                  <th>Indexed</th>
                </tr>
              </thead>
              <tbody>
                {docs.map((d) => (
                  <tr key={d.id}>
                    <td>
                      <div className="row" style={{ gap: 7 }}>
                        <BookOpen size={14} color="#0f2042" />
                        <strong>{d.title}</strong>
                      </div>
                    </td>
                    <td><Badge variant="navy">{d.doc_type.replace(/_/g, ' ')}</Badge></td>
                    <td>v{d.version}</td>
                    <td>{d.chunk_count}</td>
                    <td>
                      {d.injection_warnings?.length > 0 ? (
                        <Badge variant="amber">{d.injection_warnings.length} neutralized</Badge>
                      ) : (
                        <Badge variant="green">Clean</Badge>
                      )}
                    </td>
                    <td className="muted">{formatDate(d.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {showAdd && (
        <div className="modal-overlay" onClick={() => setShowAdd(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <h3 className="card-title">Ingest Knowledge Document</h3>
              <button className="btn btn-ghost btn-sm" onClick={() => setShowAdd(false)}>Close</button>
            </div>
            <form className="card-body" onSubmit={handleAdd}>
              <div className="field">
                <label className="label">Title (same title increments document version)</label>
                <input className="input" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
              </div>
              <div className="field">
                <label className="label">Document Type</label>
                <select className="select" value={form.doc_type} onChange={(e) => setForm({ ...form, doc_type: e.target.value })}>
                  <option value="policy">Policy</option>
                  <option value="rubric">Interview Rubric</option>
                  <option value="handbook">Handbook</option>
                  <option value="notes">Recruiter Notes</option>
                </select>
              </div>
              <div className="field">
                <label className="label">Content</label>
                <textarea className="textarea" style={{ minHeight: 170 }} required value={form.content} onChange={(e) => setForm({ ...form, content: e.target.value })} />
              </div>
              <div className="row" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowAdd(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Sanitize, Chunk &amp; Index</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export function SemanticSearchPage() {
  const [query, setQuery] = useState('Which candidates have LangGraph, RAG, and Kubernetes experience?');
  const [mode, setMode] = useState('hybrid');
  const [docType, setDocType] = useState('');
  const [ragAnswer, setRagAnswer] = useState<any>(null);
  const [searchHits, setSearchHits] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  const runSearch = async () => {
    setLoading(true);
    try {
      const [hitsRes, ragRes] = await Promise.all([
        api.post('/api/search/semantic', { query, mode, doc_type: docType || null, top_k: 6 }),
        api.post('/api/rag/query', { question: query, doc_type: docType || null, top_k: 5 }),
      ]);
      setSearchHits(hitsRes.results || []);
      setRagAnswer(ragRes);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Semantic Search & Cited RAG"
        subtitle="Hybrid BM25 + offline vector retrieval with reranking, source attribution, citation verification, and uncertainty indicators."
      />
      <div className="card" style={{ marginBottom: 18 }}>
        <div className="card-body row">
          <input
            className="input"
            style={{ flex: 1, minWidth: 260 }}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && runSearch()}
            placeholder="Ask a question across resumes, policies, rubrics, and JDs…"
          />
          <select className="select" style={{ width: 135 }} value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="hybrid">Hybrid</option>
            <option value="semantic">Semantic</option>
            <option value="keyword">Keyword</option>
          </select>
          <select className="select" style={{ width: 150 }} value={docType} onChange={(e) => setDocType(e.target.value)}>
            <option value="">All Doc Types</option>
            <option value="resume">Resumes</option>
            <option value="job_description">Job Descriptions</option>
            <option value="policy">Policies</option>
            <option value="rubric">Rubrics</option>
          </select>
          <button className="btn btn-primary" disabled={loading} onClick={runSearch}>
            {loading ? 'Searching…' : <><Send size={14} /> Query RAG</>}
          </button>
        </div>
      </div>

      {ragAnswer && (
        <div className="card" style={{ marginBottom: 18 }}>
          <div className="card-header">
            <h3 className="card-title">Grounded RAG Answer</h3>
            <div className="row">
              <Badge variant={ragAnswer.citations_verified ? 'green' : 'red'}>
                {ragAnswer.citations_verified ? 'Citations Verified' : 'Unverified Citation'}
              </Badge>
              <Badge variant="amber">Uncertainty: {ragAnswer.uncertainty_indicator}</Badge>
            </div>
          </div>
          <div className="card-body stack">
            <div style={{ whiteSpace: 'pre-wrap', fontSize: 13.5, lineHeight: 1.6 }}>{ragAnswer.answer}</div>
            {ragAnswer.missing_information?.length > 0 && (
              <Banner type="warn">
                <strong>Missing / uncertain:</strong> {ragAnswer.missing_information.join(' ')}
              </Banner>
            )}
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-header">
          <h3 className="card-title">Retrieved Source Chunks ({searchHits.length})</h3>
        </div>
        <div className="card-body stack">
          {!searchHits.length ? (
            <EmptyState title="Run a query" description="Enter a question or skill query above to retrieve ranked chunks with semantic + keyword scores." />
          ) : (
            searchHits.map((h) => (
              <div key={h.chunk_id} style={{ padding: 14, border: '1px solid #e2e8f0', borderRadius: 9, background: '#f8fafc' }}>
                <div className="row-between" style={{ marginBottom: 6 }}>
                  <div className="row">
                    <FileSearch size={14} color="#2563eb" />
                    <strong>{h.document_title}</strong>
                    <Badge variant="navy">p.{h.page_number}</Badge>
                    <Badge variant="slate">{h.doc_type}</Badge>
                    <span className="mono muted">{h.citation_id}</span>
                  </div>
                  <div className="row" style={{ fontSize: 11.5 }}>
                    <Badge variant="blue">Score: {h.score}</Badge>
                    <span className="muted">Sem {h.semantic_score} · KW {h.keyword_score}</span>
                  </div>
                </div>
                <div style={{ fontSize: 13, color: '#334155', whiteSpace: 'pre-wrap' }}>{h.content}</div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

export function WorkflowsPage() {
  const [workflows, setWorkflows] = useState<any[]>([]);
  const [detail, setDetail] = useState<any>(null);
  const [jobs, setJobs] = useState<any[]>([]);
  const [candidates, setCandidates] = useState<any[]>([]);
  const [jobId, setJobId] = useState('');
  const [candId, setCandId] = useState('');
  const [running, setRunning] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const load = () => {
    Promise.all([api.get('/api/workflows'), api.get('/api/jobs'), api.get('/api/candidates')])
      .then(([w, j, c]) => {
        setWorkflows(w.items || []);
        setJobs(j.items || []);
        setCandidates(c.items || []);
        if (j.items?.length && !jobId) setJobId(j.items[0].id);
        if (c.items?.length && !candId) setCandId(c.items[0].id);
        if (w.items?.length && !detail) {
          api.get(`/api/workflows/${w.items[0].id}`).then(setDetail);
        }
      });
  };
  useEffect(load, []);

  const trigger = async () => {
    setRunning(true);
    setError('');
    try {
      const res = await api.post('/api/workflows/run', { job_id: jobId, candidate_id: candId, include_outreach: true, require_approval: true });
      setMsg(`Executed 7-agent LangGraph workflow (${res.status}).`);
      const d = await api.get(`/api/workflows/${res.id}`);
      setDetail(d);
      load();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Agent Execution Monitor"
        subtitle="Inspect LangGraph 7-agent workflow runs, state checkpoints, conditional routing, step latencies, and approval pauses."
      />
      {msg && <Banner type="success">{msg}</Banner>}
      {error && <Banner type="error">{error}</Banner>}

      <div className="card" style={{ marginBottom: 18 }}>
        <div className="card-body row">
          <select className="select" style={{ flex: 1 }} value={jobId} onChange={(e) => setJobId(e.target.value)}>
            {jobs.map((j) => <option key={j.id} value={j.id}>{j.title}</option>)}
          </select>
          <select className="select" style={{ flex: 1 }} value={candId} onChange={(e) => setCandId(e.target.value)}>
            {candidates.map((c) => <option key={c.id} value={c.id}>{c.full_name}</option>)}
          </select>
          <button className="btn btn-primary" disabled={running || !jobId || !candId} onClick={trigger}>
            <Play size={14} /> {running ? 'Executing LangGraph…' : 'Launch 7-Agent Workflow'}
          </button>
        </div>
      </div>

      <div className="grid-2" style={{ gridTemplateColumns: '360px 1fr' }}>
        <div className="card">
          <div className="card-header"><h3 className="card-title">Execution History</h3></div>
          <div className="card-body stack" style={{ gap: 8 }}>
            {workflows.map((w) => (
              <button
                key={w.id}
                onClick={() => api.get(`/api/workflows/${w.id}`).then(setDetail)}
                style={{
                  textAlign: 'left', padding: 11, borderRadius: 8, cursor: 'pointer', fontFamily: 'inherit',
                  border: detail?.id === w.id ? '2px solid #2563eb' : '1px solid #e2e8f0',
                  background: detail?.id === w.id ? '#eff6ff' : '#fff',
                }}
              >
                <div style={{ fontWeight: 700, fontSize: 13 }}>{w.candidate_name}</div>
                <div className="muted" style={{ fontSize: 11.5, margin: '2px 0 6px' }}>{w.job_title}</div>
                <div className="row-between">
                  <StatusBadge status={w.status} />
                  <span className="muted" style={{ fontSize: 11 }}>{formatDate(w.started_at)}</span>
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div className="row">
              <Cpu size={16} color="#0f2042" />
              <h3 className="card-title">Agent Trace &amp; Checkpoints</h3>
            </div>
            {detail && <StatusBadge status={detail.status} />}
          </div>
          <div className="card-body stack">
            {!detail ? (
              <EmptyState title="Select a workflow" description="Inspect every agent handoff, step latency, and checkpoint state." />
            ) : (
              (detail.logs || []).map((l: any, idx: number) => (
                <div key={l.id} style={{ display: 'flex', gap: 12, padding: 12, borderRadius: 8, border: '1px solid #e2e8f0', background: '#f8fafc' }}>
                  <div style={{ width: 26, height: 26, borderRadius: '50%', background: '#0f2042', color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 12, fontWeight: 700, flexShrink: 0 }}>
                    {idx + 1}
                  </div>
                  <div style={{ flex: 1 }}>
                    <div className="row-between">
                      <strong>{l.agent_name}</strong>
                      <div className="row">
                        <Badge variant="slate">{l.latency_ms} ms</Badge>
                        <StatusBadge status={l.status} />
                      </div>
                    </div>
                    <div className="mono muted" style={{ fontSize: 11.5 }}>{l.step_name}</div>
                    <div style={{ fontSize: 13, marginTop: 4 }}>{l.message}</div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
