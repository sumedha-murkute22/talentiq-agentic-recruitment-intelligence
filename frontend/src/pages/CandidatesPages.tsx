import React, { useEffect, useRef, useState } from 'react';
import { AlertTriangle, ArrowLeft, Cpu, Eye, FileText, Search, Upload } from 'lucide-react';
import { api } from '../api/client';
import { PageId } from '../components/Layout';
import { Badge, Banner, EmptyState, LoadingState, PageHeader, StatusBadge, formatDate, pct } from '../components/UI';

export function CandidatesPage({
  onSelectCandidate,
  onNavigate,
}: {
  onSelectCandidate: (id: string) => void;
  onNavigate: (page: PageId) => void;
}) {
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [stage, setStage] = useState('');
  const [error, setError] = useState('');

  const load = () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search) params.set('search', search);
    if (stage) params.set('stage', stage);
    api
      .get(`/api/candidates?${params.toString()}`)
      .then((r) => setItems(r.items || []))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };
  useEffect(load, [stage]);

  return (
    <div>
      <PageHeader
        title="Candidate Pipeline"
        subtitle="Filter, inspect evidence-backed candidate profiles, and launch multi-agent assessments."
        actions={
          <button className="btn btn-primary" onClick={() => onNavigate('upload')}>
            <Upload size={15} /> Upload Resume
          </button>
        }
      />
      {error && <Banner type="error">{error}</Banner>}

      <div className="card" style={{ marginBottom: 18 }}>
        <div className="card-body row">
          <div style={{ flex: 1, minWidth: 240, position: 'relative' }}>
            <input
              className="input"
              placeholder="Search by name, title, skill, or email…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && load()}
            />
          </div>
          <select className="select" style={{ width: 180 }} value={stage} onChange={(e) => setStage(e.target.value)}>
            <option value="">All Stages</option>
            <option value="new">New</option>
            <option value="screened">Screened</option>
            <option value="assessed">Assessed</option>
            <option value="interview">Interview</option>
            <option value="outreach">Outreach</option>
            <option value="on_hold">On Hold</option>
          </select>
          <button className="btn btn-navy" onClick={load}>
            <Search size={14} /> Filter
          </button>
        </div>
      </div>

      <div className="card">
        {loading ? (
          <LoadingState />
        ) : !items.length ? (
          <EmptyState
            title="No matching candidates"
            description="Upload PDF, DOCX, or TXT resumes to extract structured profiles and index them for hybrid search."
            action={<button className="btn btn-primary" onClick={() => onNavigate('upload')}>Upload Resume</button>}
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Candidate</th>
                  <th>Role / Title</th>
                  <th>Exp.</th>
                  <th>Top Skills</th>
                  <th>Stage</th>
                  <th>Evidence Band</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <div style={{ fontWeight: 700, color: '#0f2042' }}>{c.full_name}</div>
                      <div className="muted" style={{ fontSize: 12 }}>{c.location || c.email || '—'}</div>
                    </td>
                    <td>{c.current_title || '—'}</td>
                    <td>{c.years_experience ? `${c.years_experience} yrs` : '—'}</td>
                    <td>
                      <div className="chip-list">
                        {(c.skills || []).slice(0, 4).map((s: string) => (
                          <Badge key={s} variant="blue">{s}</Badge>
                        ))}
                        {(c.skills || []).length > 4 && (
                          <Badge variant="slate">+{c.skills.length - 4}</Badge>
                        )}
                      </div>
                    </td>
                    <td><StatusBadge status={c.pipeline_stage} /></td>
                    <td>
                      {c.latest_alignment_band ? (
                        <div>
                          <StatusBadge status={c.latest_alignment_band} />
                          <span className="muted" style={{ fontSize: 11.5, marginLeft: 6 }}>
                            {pct(c.latest_coverage_ratio)}
                          </span>
                        </div>
                      ) : (
                        <span className="muted">Not assessed</span>
                      )}
                    </td>
                    <td>
                      <button className="btn btn-secondary btn-sm" onClick={() => onSelectCandidate(c.id)}>
                        <Eye size={13} /> Profile
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export function ResumeUploadPage({
  onSelectCandidate,
}: {
  onSelectCandidate: (id: string) => void;
}) {
  const [projects, setProjects] = useState<any[]>([]);
  const [projectId, setProjectId] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [drag, setDrag] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api.get('/api/projects').then((r) => {
      setProjects(r.items || []);
      if (r.items?.length) setProjectId(r.items[0].id);
    });
  }, []);

  const handleUpload = async () => {
    if (!file) return;
    setUploading(true);
    setError('');
    setResult(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      if (projectId) fd.append('project_id', projectId);
      const res = await api.post('/api/resumes/upload', fd);
      setResult(res);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Resume Upload & Extraction"
        subtitle="Upload PDF, DOCX, or TXT resumes for validation, duplicate detection, prompt-injection sanitization, structured parsing, and RAG indexing."
      />
      {error && <Banner type="error">{error}</Banner>}

      <div className="grid-2">
        <div className="card">
          <div className="card-header"><h3 className="card-title">Upload Document</h3></div>
          <div className="card-body stack">
            <div className="field">
              <label className="label">Assign to Recruitment Project</label>
              <select className="select" value={projectId} onChange={(e) => setProjectId(e.target.value)}>
                <option value="">— Unassigned —</option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>

            <div
              className={`dropzone ${drag ? 'drag' : ''}`}
              onClick={() => inputRef.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDrag(false);
                if (e.dataTransfer.files?.[0]) setFile(e.dataTransfer.files[0]);
              }}
            >
              <Upload size={28} color="#2563eb" style={{ marginBottom: 8 }} />
              <div style={{ fontWeight: 700, color: '#0f2042' }}>
                {file ? file.name : 'Click or drag & drop a resume file'}
              </div>
              <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                Supported: PDF, DOCX, TXT, MD (max 15 MB)
              </div>
              <input
                ref={inputRef}
                type="file"
                accept=".pdf,.docx,.txt,.md"
                style={{ display: 'none' }}
                onChange={(e) => e.target.files?.[0] && setFile(e.target.files[0])}
              />
            </div>

            <button
              className="btn btn-primary"
              disabled={!file || uploading}
              onClick={handleUpload}
            >
              {uploading ? 'Processing & Indexing…' : 'Upload, Extract & Index Resume'}
            </button>
          </div>
        </div>

        <div className="card">
          <div className="card-header"><h3 className="card-title">Extraction Result</h3></div>
          <div className="card-body">
            {!result ? (
              <EmptyState
                title="Waiting for upload"
                description="Once processed, extracted skills, version metadata, uncertainty flags, and prompt-injection warnings will appear here."
              />
            ) : (
              <div className="stack">
                <Banner type="success">
                  Parsed <strong>{result.candidate_name}</strong> (v{result.version}, {result.page_count} page(s)) and indexed into RAG knowledge base.
                </Banner>
                {result.is_duplicate && (
                  <Banner type="warn">Duplicate file hash detected inside your organisation. Versioned safely.</Banner>
                )}
                {result.injection_warnings?.length > 0 && (
                  <Banner type="warn">
                    <strong>Prompt-injection attempt neutralized:</strong>{' '}
                    {result.injection_warnings.join(', ')}
                  </Banner>
                )}
                <div>
                  <div className="label">Extracted Skills</div>
                  <div className="chip-list" style={{ marginTop: 6 }}>
                    {(result.extracted?.skills || []).map((s: string) => (
                      <Badge key={s} variant="blue">{s}</Badge>
                    ))}
                  </div>
                </div>
                {result.extracted?.uncertainties?.length > 0 && (
                  <div>
                    <div className="label">Flagged Missing / Uncertain Fields</div>
                    <ul style={{ margin: '4px 0', paddingLeft: 18, fontSize: 12.5, color: '#92400e' }}>
                      {result.extracted.uncertainties.map((u: string, i: number) => <li key={i}>{u}</li>)}
                    </ul>
                  </div>
                )}
                <div className="row">
                  <button className="btn btn-navy btn-sm" onClick={() => onSelectCandidate(result.candidate_id)}>
                    Open Candidate Profile
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export function CandidateProfilePage({
  candidateId,
  onBack,
  onNavigate,
}: {
  candidateId: string;
  onBack: () => void;
  onNavigate: (page: PageId) => void;
}) {
  const [cand, setCand] = useState<any>(null);
  const [jobs, setJobs] = useState<any[]>([]);
  const [selectedJob, setSelectedJob] = useState('');
  const [running, setRunning] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const load = () => {
    Promise.all([api.get(`/api/candidates/${candidateId}`), api.get('/api/jobs')])
      .then(([c, j]) => {
        setCand(c);
        setJobs(j.items || []);
        if (j.items?.length && !selectedJob) setSelectedJob(j.items[0].id);
      })
      .catch((e) => setError(e.message));
  };
  useEffect(load, [candidateId]);

  const updateStage = async (stage: string) => {
    await api.put(`/api/candidates/${candidateId}`, { pipeline_stage: stage });
    setMsg(`Pipeline stage updated to '${stage}'.`);
    load();
  };

  const runAgentWorkflow = async () => {
    if (!selectedJob) return;
    setRunning(true);
    setError('');
    try {
      const wf = await api.post('/api/workflows/run', {
        job_id: selectedJob,
        candidate_id: candidateId,
        include_outreach: true,
        require_approval: true,
      });
      setMsg(`LangGraph 7-agent workflow completed (${wf.status}). Assessment saved & outreach paused in Approval Centre.`);
      load();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setRunning(false);
    }
  };

  if (!cand) return <LoadingState label="Loading candidate profile…" />;

  return (
    <div>
      <button className="btn btn-ghost btn-sm" onClick={onBack} style={{ marginBottom: 10 }}>
        <ArrowLeft size={14} /> Back to Pipeline
      </button>

      <PageHeader
        title={cand.full_name}
        subtitle={`${cand.current_title || 'Candidate'} · ${cand.location || 'Location not stated'} · ${cand.years_experience || 0} yrs documented experience`}
        actions={
          <div className="row">
            <select
              className="select"
              style={{ width: 150, padding: '6px 10px' }}
              value={cand.pipeline_stage}
              onChange={(e) => updateStage(e.target.value)}
            >
              {['new', 'screened', 'assessed', 'interview', 'outreach', 'on_hold'].map((s) => (
                <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
              ))}
            </select>
            <select
              className="select"
              style={{ width: 220, padding: '6px 10px' }}
              value={selectedJob}
              onChange={(e) => setSelectedJob(e.target.value)}
            >
              {jobs.map((j) => <option key={j.id} value={j.id}>{j.title}</option>)}
            </select>
            <button className="btn btn-primary" disabled={running || !selectedJob} onClick={runAgentWorkflow}>
              <Cpu size={14} /> {running ? 'Running Agents…' : 'Run AI Assessment'}
            </button>
          </div>
        }
      />

      {error && <Banner type="error">{error}</Banner>}
      {msg && <Banner type="success">{msg}</Banner>}

      <div className="grid-2">
        <div className="stack" style={{ gap: 16 }}>
          <div className="card">
            <div className="card-header"><h3 className="card-title">Documented Profile Summary</h3></div>
            <div className="card-body stack">
              <div style={{ fontSize: 13.5, color: '#334155' }}>{cand.summary || 'No summary extracted.'}</div>
              <div className="row muted" style={{ fontSize: 12.5 }}>
                <span>Email: {cand.email || 'Not stated'}</span>
                <span>Phone: {cand.phone || 'Not stated'}</span>
              </div>
              <div>
                <div className="label" style={{ marginBottom: 6 }}>Extracted Skills</div>
                <div className="chip-list">
                  {(cand.skills || []).map((s: string) => <Badge key={s} variant="blue">{s}</Badge>)}
                </div>
              </div>
            </div>
          </div>

          <div className="card">
            <div className="card-header"><h3 className="card-title">Employment History &amp; Education</h3></div>
            <div className="card-body stack">
              {(cand.employment_history || []).map((h: any, i: number) => (
                <div key={i} style={{ paddingBottom: 8, borderBottom: '1px solid #f1f5f9', fontSize: 13 }}>
                  {h.role_line || JSON.stringify(h)}
                </div>
              ))}
              {cand.education?.length > 0 && (
                <div>
                  <div className="label" style={{ marginBottom: 4 }}>Education</div>
                  {cand.education.map((e: any, i: number) => (
                    <div key={i} style={{ fontSize: 13 }}>{e.entry || JSON.stringify(e)}</div>
                  ))}
                </div>
              )}
              {cand.certifications?.length > 0 && (
                <div>
                  <div className="label" style={{ marginBottom: 4 }}>Certifications</div>
                  <div className="chip-list">
                    {cand.certifications.map((ct: string, i: number) => <Badge key={i} variant="navy">{ct}</Badge>)}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="stack" style={{ gap: 16 }}>
          {cand.uncertainties?.length > 0 && (
            <Banner type="warn">
              <div>
                <strong className="row" style={{ gap: 6 }}>
                  <AlertTriangle size={14} /> Flagged Uncertainties / Missing Information
                </strong>
                <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
                  {cand.uncertainties.map((u: string, i: number) => <li key={i}>{u}</li>)}
                </ul>
              </div>
            </Banner>
          )}

          <div className="card">
            <div className="card-header">
              <h3 className="card-title">AI Assessment Reports ({cand.assessments?.length || 0})</h3>
              <button className="btn btn-ghost btn-sm" onClick={() => onNavigate('assessments')}>Open All</button>
            </div>
            <div className="card-body stack">
              {(cand.assessments || []).map((a: any) => (
                <div key={a.id} style={{ padding: 12, borderRadius: 8, border: '1px solid #e2e8f0', background: '#f8fafc' }}>
                  <div className="row-between">
                    <StatusBadge status={a.alignment_band} />
                    <span className="muted" style={{ fontSize: 12 }}>Evidence Coverage: <strong>{pct(a.coverage_ratio)}</strong></span>
                  </div>
                  <div style={{ fontSize: 13, marginTop: 6 }}>{a.executive_summary}</div>
                </div>
              ))}
              {!cand.assessments?.length && <div className="muted">No assessments run yet. Click “Run AI Assessment” above.</div>}
            </div>
          </div>

          <div className="card">
            <div className="card-header"><h3 className="card-title">Resume Versions</h3></div>
            <div className="card-body stack">
              {(cand.resumes || []).map((r: any) => (
                <div key={r.id} className="row-between" style={{ fontSize: 13 }}>
                  <div className="row">
                    <FileText size={14} color="#0f2042" />
                    <strong>{r.filename}</strong>
                    <Badge variant="slate">v{r.version}</Badge>
                    {r.is_duplicate && <Badge variant="amber">duplicate hash</Badge>}
                  </div>
                  <span className="muted" style={{ fontSize: 12 }}>{r.page_count}p · {formatDate(r.created_at)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
