import React, { useEffect, useState } from 'react';
import { Briefcase, Plus, Sparkles } from 'lucide-react';
import { api } from '../api/client';
import { Badge, Banner, LoadingState, PageHeader, StatusBadge, formatDate } from '../components/UI';

export function ProjectsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    name: '',
    department: 'Engineering',
    description: '',
    target_hires: 2,
    hiring_manager: '',
  });
  const [error, setError] = useState('');
  const [msg, setMsg] = useState('');

  const load = () => {
    setLoading(true);
    api.get('/api/projects').then((r) => setItems(r.items || [])).catch((e) => setError(e.message)).finally(() => setLoading(false));
  };
  useEffect(load, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      await api.post('/api/projects', form);
      setMsg('Recruitment project created.');
      setShowCreate(false);
      setForm({ name: '', department: 'Engineering', description: '', target_hires: 2, hiring_manager: '' });
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title="Recruitment Projects"
        subtitle="Manage hiring portfolios, department owners, and target headcount."
        actions={
          <button className="btn btn-primary" onClick={() => setShowCreate(true)}>
            <Plus size={15} /> New Project
          </button>
        }
      />
      {error && <Banner type="error">{error}</Banner>}
      {msg && <Banner type="success">{msg}</Banner>}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="grid-3">
          {items.map((p) => (
            <div key={p.id} className="card">
              <div className="card-header">
                <h3 className="card-title">{p.name}</h3>
                <StatusBadge status={p.status} />
              </div>
              <div className="card-body stack" style={{ gap: 10 }}>
                <div className="muted" style={{ fontSize: 13 }}>{p.description || 'No description provided.'}</div>
                <div className="row" style={{ gap: 8 }}>
                  <Badge variant="navy">{p.department}</Badge>
                  <Badge variant="blue">Target: {p.target_hires}</Badge>
                </div>
                <div className="row-between" style={{ paddingTop: 10, borderTop: '1px solid #f1f5f9', fontSize: 12.5 }}>
                  <span><strong>{p.jobs_count}</strong> open jobs</span>
                  <span><strong>{p.candidates_count}</strong> candidates</span>
                </div>
                <div className="muted" style={{ fontSize: 11.5 }}>
                  Hiring Manager: {p.hiring_manager || 'Unassigned'} · {formatDate(p.created_at)}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {showCreate && (
        <div className="modal-overlay" onClick={() => setShowCreate(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <h3 className="card-title">Create Recruitment Project</h3>
              <button className="btn btn-ghost btn-sm" onClick={() => setShowCreate(false)}>Close</button>
            </div>
            <form className="card-body" onSubmit={handleCreate}>
              <div className="field">
                <label className="label">Project Name</label>
                <input className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              </div>
              <div className="grid-2">
                <div className="field">
                  <label className="label">Department</label>
                  <input className="input" value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} />
                </div>
                <div className="field">
                  <label className="label">Target Hires</label>
                  <input className="input" type="number" min={1} value={form.target_hires} onChange={(e) => setForm({ ...form, target_hires: Number(e.target.value) })} />
                </div>
              </div>
              <div className="field">
                <label className="label">Hiring Manager</label>
                <input className="input" value={form.hiring_manager} onChange={(e) => setForm({ ...form, hiring_manager: e.target.value })} />
              </div>
              <div className="field">
                <label className="label">Description</label>
                <textarea className="textarea" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
              </div>
              <div className="row" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowCreate(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Create Project</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export function JobsPage() {
  const [jobs, setJobs] = useState<any[]>([]);
  const [projects, setProjects] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [selected, setSelected] = useState<any>(null);
  const [form, setForm] = useState({
    project_id: '',
    title: '',
    location: 'Remote',
    seniority: 'Senior',
    raw_description: '',
  });
  const [error, setError] = useState('');
  const [msg, setMsg] = useState('');

  const load = () => {
    setLoading(true);
    Promise.all([api.get('/api/jobs'), api.get('/api/projects')])
      .then(([j, p]) => {
        setJobs(j.items || []);
        setProjects(p.items || []);
        if (p.items?.length && !form.project_id) {
          setForm((prev) => ({ ...prev, project_id: p.items[0].id }));
        }
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };
  useEffect(load, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      await api.post('/api/jobs', form);
      setMsg('Job created, analyzed, and indexed into the RAG knowledge base.');
      setShowCreate(false);
      setForm({ project_id: projects[0]?.id || '', title: '', location: 'Remote', seniority: 'Senior', raw_description: '' });
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const reanalyze = async (jobId: string) => {
    try {
      await api.post(`/api/jobs/${jobId}/analyze`, {});
      setMsg('Job requirements re-analyzed.');
      load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title="Job Descriptions"
        subtitle="AI-analyzed requisitions with extracted required skills, preferred skills, and responsibilities."
        actions={
          <button className="btn btn-primary" onClick={() => setShowCreate(true)}>
            <Plus size={15} /> Add Job Description
          </button>
        }
      />
      {error && <Banner type="error">{error}</Banner>}
      {msg && <Banner type="success">{msg}</Banner>}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="stack" style={{ gap: 14 }}>
          {jobs.map((j) => (
            <div key={j.id} className="card">
              <div className="card-header">
                <div className="row">
                  <Briefcase size={16} color="#0f2042" />
                  <h3 className="card-title">{j.title}</h3>
                  <Badge variant="navy">{j.seniority}</Badge>
                  <StatusBadge status={j.status} />
                </div>
                <div className="row">
                  <button className="btn btn-secondary btn-sm" onClick={() => reanalyze(j.id)}>
                    <Sparkles size={13} /> Re-Analyze
                  </button>
                  <button className="btn btn-ghost btn-sm" onClick={() => setSelected(j)}>
                    View Details
                  </button>
                </div>
              </div>
              <div className="card-body stack" style={{ gap: 10 }}>
                <div className="muted" style={{ fontSize: 12.5 }}>
                  Project: <strong>{j.project_name}</strong> · Location: {j.location} · Experience:{' '}
                  <strong>{j.min_years_experience || 0}+ yrs</strong>
                </div>
                <div>
                  <div style={{ fontSize: 11.5, fontWeight: 700, color: '#475569', marginBottom: 5 }}>
                    REQUIRED SKILLS
                  </div>
                  <div className="chip-list">
                    {(j.required_skills || []).map((s: string) => (
                      <Badge key={s} variant="blue">{s}</Badge>
                    ))}
                  </div>
                </div>
                {j.preferred_skills?.length > 0 && (
                  <div>
                    <div style={{ fontSize: 11.5, fontWeight: 700, color: '#475569', marginBottom: 5 }}>
                      PREFERRED SKILLS
                    </div>
                    <div className="chip-list">
                      {j.preferred_skills.map((s: string) => (
                        <Badge key={s} variant="slate">{s}</Badge>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {showCreate && (
        <div className="modal-overlay" onClick={() => setShowCreate(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <h3 className="card-title">Add &amp; Analyze Job Description</h3>
              <button className="btn btn-ghost btn-sm" onClick={() => setShowCreate(false)}>Close</button>
            </div>
            <form className="card-body" onSubmit={handleCreate}>
              <div className="field">
                <label className="label">Recruitment Project</label>
                <select className="select" required value={form.project_id} onChange={(e) => setForm({ ...form, project_id: e.target.value })}>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label className="label">Job Title</label>
                <input className="input" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Senior Platform Engineer" />
              </div>
              <div className="grid-2">
                <div className="field">
                  <label className="label">Location</label>
                  <input className="input" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} />
                </div>
                <div className="field">
                  <label className="label">Seniority</label>
                  <input className="input" value={form.seniority} onChange={(e) => setForm({ ...form, seniority: e.target.value })} />
                </div>
              </div>
              <div className="field">
                <label className="label">Raw Job Description</label>
                <textarea
                  className="textarea"
                  style={{ minHeight: 160 }}
                  required
                  value={form.raw_description}
                  onChange={(e) => setForm({ ...form, raw_description: e.target.value })}
                  placeholder="Paste requirements, preferred skills, and responsibilities…"
                />
              </div>
              <div className="row" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn btn-secondary" onClick={() => setShowCreate(false)}>Cancel</button>
                <button type="submit" className="btn btn-primary">Save &amp; Analyze</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {selected && (
        <div className="modal-overlay" onClick={() => setSelected(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <h3 className="card-title">{selected.title}</h3>
              <button className="btn btn-ghost btn-sm" onClick={() => setSelected(null)}>Close</button>
            </div>
            <div className="card-body stack">
              <div>
                <div className="label">Technical Requirements</div>
                <ul style={{ margin: '6px 0', paddingLeft: 18 }}>
                  {(selected.technical_requirements || []).map((r: string, i: number) => <li key={i}>{r}</li>)}
                </ul>
              </div>
              <div>
                <div className="label">Responsibilities</div>
                <ul style={{ margin: '6px 0', paddingLeft: 18 }}>
                  {(selected.responsibilities || []).map((r: string, i: number) => <li key={i}>{r}</li>)}
                </ul>
              </div>
              <div>
                <div className="label">Raw Description</div>
                <pre style={{ whiteSpace: 'pre-wrap', background: '#f8fafc', padding: 12, borderRadius: 8, fontSize: 12.5 }}>
                  {selected.raw_description}
                </pre>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
