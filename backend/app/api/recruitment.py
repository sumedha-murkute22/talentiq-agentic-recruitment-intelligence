"""Projects, Jobs, Candidates, and Resume Processing endpoints."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.core.config import settings
from app.core.logging import record_audit_log
from app.core.security import compute_sha256, safe_filename
from app.db.models import Assessment, Candidate, Job, Project, Resume
from app.db.session import get_db
from app.schemas.api import (
    CandidateUpdate,
    JobAnalysisOutput,
    JobCreate,
    JobUpdate,
    ProjectCreate,
    ProjectUpdate,
    ResumeExtractionOutput,
)
from app.services.document_service import (
    clean_and_sanitize_pages,
    deterministic_parse_job,
    deterministic_parse_resume,
    extract_pages_from_bytes,
    validate_upload_file,
)
from app.services.llm_service import llm_service
from app.services.rag_service import ingest_document

router = APIRouter(prefix="/api", tags=["Recruitment"])


# ---------- Projects ----------

@router.get("/projects")
def list_projects(
    status: Optional[str] = None,
    search: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("projects:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Project).filter(Project.org_id == ctx.org_id)
    if status:
        q = q.filter(Project.status == status)
    if search:
        s = f"%{search.strip()}%"
        q = q.filter(Project.name.ilike(s) | Project.department.ilike(s))
    projects = q.order_by(Project.created_at.desc()).all()
    items = []
    for p in projects:
        jobs_count = db.query(Job).filter(Job.org_id == ctx.org_id, Job.project_id == p.id).count()
        cands_count = db.query(Candidate).filter(Candidate.org_id == ctx.org_id, Candidate.project_id == p.id).count()
        items.append({
            "id": p.id,
            "name": p.name,
            "department": p.department,
            "description": p.description,
            "status": p.status,
            "target_hires": p.target_hires,
            "hiring_manager": p.hiring_manager,
            "jobs_count": jobs_count,
            "candidates_count": cands_count,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return {"items": items, "total": len(items)}


@router.post("/projects", status_code=201)
def create_project(
    payload: ProjectCreate,
    ctx: AuthContext = Depends(require_permission("projects:write")),
    db: Session = Depends(get_db),
):
    project = Project(
        org_id=ctx.org_id,
        name=payload.name.strip(),
        department=payload.department.strip(),
        description=payload.description,
        target_hires=payload.target_hires,
        hiring_manager=payload.hiring_manager,
        status=payload.status,
        created_by=ctx.user.id,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    record_audit_log(db, ctx.org_id, "project.create", "project", project.id, user_id=ctx.user.id, details={"name": project.name})
    return {"id": project.id, "name": project.name, "department": project.department, "status": project.status, "target_hires": project.target_hires}


@router.put("/projects/{project_id}")
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    ctx: AuthContext = Depends(require_permission("projects:write")),
    db: Session = Depends(get_db),
):
    p = db.query(Project).filter(Project.id == project_id, Project.org_id == ctx.org_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Project not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(p, field, val)
    db.commit()
    record_audit_log(db, ctx.org_id, "project.update", "project", p.id, user_id=ctx.user.id)
    return {"id": p.id, "name": p.name, "status": p.status, "department": p.department, "target_hires": p.target_hires}


# ---------- Jobs ----------

@router.get("/jobs")
def list_jobs(
    project_id: Optional[str] = None,
    status: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("jobs:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Job).filter(Job.org_id == ctx.org_id)
    if project_id:
        q = q.filter(Job.project_id == project_id)
    if status:
        q = q.filter(Job.status == status)
    jobs = q.order_by(Job.created_at.desc()).all()
    proj_map = {p.id: p.name for p in db.query(Project).filter(Project.org_id == ctx.org_id).all()}
    return {
        "items": [
            {
                "id": j.id,
                "project_id": j.project_id,
                "project_name": proj_map.get(j.project_id, ""),
                "title": j.title,
                "location": j.location,
                "seniority": j.seniority,
                "status": j.status,
                "raw_description": j.raw_description,
                "required_skills": j.required_skills or [],
                "preferred_skills": j.preferred_skills or [],
                "min_years_experience": j.min_years_experience or 0,
                "technical_requirements": j.technical_requirements or [],
                "responsibilities": j.responsibilities or [],
                "analysis_status": j.analysis_status,
                "created_at": j.created_at.isoformat() if j.created_at else None,
            }
            for j in jobs
        ],
        "total": len(jobs),
    }


@router.post("/jobs", status_code=201)
def create_job(
    payload: JobCreate,
    ctx: AuthContext = Depends(require_permission("jobs:write")),
    db: Session = Depends(get_db),
):
    proj = db.query(Project).filter(Project.id == payload.project_id, Project.org_id == ctx.org_id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found in your organisation.")

    def _fallback():
        return deterministic_parse_job(payload.raw_description, payload.title)

    parsed, trace = llm_service.generate_structured(
        db=db,
        org_id=ctx.org_id,
        task_name="job_analysis",
        system_prompt="Analyze the job description and extract required skills, preferred skills, experience, technical requirements, and responsibilities.",
        user_prompt=f"Title: {payload.title}\n\n{payload.raw_description[:5000]}",
        schema=JobAnalysisOutput,
        deterministic_fallback=_fallback,
    )
    data = parsed.model_dump()
    job = Job(
        org_id=ctx.org_id,
        project_id=proj.id,
        title=payload.title.strip(),
        location=payload.location,
        seniority=payload.seniority,
        raw_description=payload.raw_description,
        required_skills=payload.required_skills if payload.required_skills is not None else data["required_skills"],
        preferred_skills=payload.preferred_skills if payload.preferred_skills is not None else data["preferred_skills"],
        min_years_experience=payload.min_years_experience if payload.min_years_experience is not None else data["min_years_experience"],
        technical_requirements=data["technical_requirements"],
        responsibilities=data["responsibilities"],
        analysis_json={**data, "llm_trace": trace},
        analysis_status="completed",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    # Also index JD in RAG knowledge base
    ingest_document(
        db=db, org_id=ctx.org_id, title=f"JD: {job.title}",
        pages=[{"page": 1, "text": job.raw_description}],
        doc_type="job_description", project_id=proj.id,
        metadata_json={"job_id": job.id, "title": job.title},
        created_by=ctx.user.id,
    )
    record_audit_log(db, ctx.org_id, "job.create", "job", job.id, user_id=ctx.user.id, details={"title": job.title})
    return {
        "id": job.id,
        "title": job.title,
        "required_skills": job.required_skills,
        "preferred_skills": job.preferred_skills,
        "min_years_experience": job.min_years_experience,
        "technical_requirements": job.technical_requirements,
        "responsibilities": job.responsibilities,
        "analysis_status": job.analysis_status,
        "llm_trace": trace,
    }


@router.post("/jobs/{job_id}/analyze")
def analyze_job(
    job_id: str,
    ctx: AuthContext = Depends(require_permission("jobs:write")),
    db: Session = Depends(get_db),
):
    job = db.query(Job).filter(Job.id == job_id, Job.org_id == ctx.org_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    parsed, trace = llm_service.generate_structured(
        db=db, org_id=ctx.org_id, task_name="job_analysis",
        system_prompt="Extract structured job requirements.",
        user_prompt=f"Title: {job.title}\n\n{job.raw_description[:5000]}",
        schema=JobAnalysisOutput,
        deterministic_fallback=lambda: deterministic_parse_job(job.raw_description, job.title),
    )
    data = parsed.model_dump()
    job.required_skills = data["required_skills"]
    job.preferred_skills = data["preferred_skills"]
    job.min_years_experience = data["min_years_experience"]
    job.technical_requirements = data["technical_requirements"]
    job.responsibilities = data["responsibilities"]
    job.analysis_json = {**data, "llm_trace": trace}
    job.analysis_status = "completed"
    db.commit()
    return {"id": job.id, "analysis": data, "llm_trace": trace}


@router.put("/jobs/{job_id}")
def update_job(
    job_id: str,
    payload: JobUpdate,
    ctx: AuthContext = Depends(require_permission("jobs:write")),
    db: Session = Depends(get_db),
):
    job = db.query(Job).filter(Job.id == job_id, Job.org_id == ctx.org_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(job, field, val)
    db.commit()
    return {"id": job.id, "title": job.title, "status": job.status}


# ---------- Candidates & Resumes ----------

@router.get("/candidates")
def list_candidates(
    project_id: Optional[str] = None,
    stage: Optional[str] = None,
    search: Optional[str] = None,
    skill: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("candidates:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Candidate).filter(Candidate.org_id == ctx.org_id)
    if project_id:
        q = q.filter(Candidate.project_id == project_id)
    if stage:
        q = q.filter(Candidate.pipeline_stage == stage)
    rows = q.order_by(Candidate.created_at.desc()).all()

    if search:
        sl = search.lower().strip()
        rows = [
            c for c in rows
            if sl in (c.full_name or "").lower()
            or sl in (c.current_title or "").lower()
            or sl in (c.email or "").lower()
            or sl in " ".join(c.skills or []).lower()
        ]
    if skill:
        sk = skill.lower().strip()
        rows = [c for c in rows if any(sk in s.lower() for s in (c.skills or []))]

    total = len(rows)
    start = (page - 1) * page_size
    paged = rows[start : start + page_size]
    proj_map = {p.id: p.name for p in db.query(Project).filter(Project.org_id == ctx.org_id).all()}

    items = []
    for c in paged:
        latest_assess = (
            db.query(Assessment)
            .filter(Assessment.org_id == ctx.org_id, Assessment.candidate_id == c.id)
            .order_by(Assessment.created_at.desc())
            .first()
        )
        res_count = db.query(Resume).filter(Resume.org_id == ctx.org_id, Resume.candidate_id == c.id).count()
        items.append({
            "id": c.id,
            "project_id": c.project_id,
            "project_name": proj_map.get(c.project_id, "Unassigned"),
            "full_name": c.full_name,
            "email": c.email,
            "location": c.location,
            "current_title": c.current_title,
            "years_experience": c.years_experience or 0,
            "pipeline_stage": c.pipeline_stage,
            "skills": c.skills or [],
            "uncertainties_count": len(c.uncertainties or []),
            "resume_versions": res_count,
            "latest_alignment_band": latest_assess.alignment_band if latest_assess else None,
            "latest_coverage_ratio": latest_assess.coverage_ratio if latest_assess else None,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        })
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/candidates/{candidate_id}")
def get_candidate(
    candidate_id: str,
    ctx: AuthContext = Depends(require_permission("candidates:read")),
    db: Session = Depends(get_db),
):
    c = db.query(Candidate).filter(Candidate.id == candidate_id, Candidate.org_id == ctx.org_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    resumes = (
        db.query(Resume)
        .filter(Resume.org_id == ctx.org_id, Resume.candidate_id == c.id)
        .order_by(Resume.version.desc())
        .all()
    )
    assessments = (
        db.query(Assessment)
        .filter(Assessment.org_id == ctx.org_id, Assessment.candidate_id == c.id)
        .order_by(Assessment.created_at.desc())
        .all()
    )
    return {
        "id": c.id,
        "project_id": c.project_id,
        "full_name": c.full_name,
        "email": c.email,
        "phone": c.phone,
        "location": c.location,
        "current_title": c.current_title,
        "years_experience": c.years_experience or 0,
        "pipeline_stage": c.pipeline_stage,
        "summary": c.summary,
        "skills": c.skills or [],
        "education": c.education or [],
        "employment_history": c.employment_history or [],
        "certifications": c.certifications or [],
        "projects": c.projects_list or [],
        "achievements": c.achievements or [],
        "uncertainties": c.uncertainties or [],
        "resumes": [
            {
                "id": r.id,
                "filename": r.filename,
                "file_type": r.file_type,
                "file_size_bytes": r.file_size_bytes,
                "version": r.version,
                "page_count": r.page_count,
                "is_duplicate": r.is_duplicate,
                "processing_status": r.processing_status,
                "extraction_flags": r.extraction_flags or [],
                "injection_warnings": r.injection_warnings or [],
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in resumes
        ],
        "assessments": [
            {
                "id": a.id,
                "job_id": a.job_id,
                "alignment_band": a.alignment_band,
                "coverage_ratio": a.coverage_ratio,
                "executive_summary": a.executive_summary,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in assessments
        ],
    }


@router.put("/candidates/{candidate_id}")
def update_candidate(
    candidate_id: str,
    payload: CandidateUpdate,
    ctx: AuthContext = Depends(require_permission("candidates:write")),
    db: Session = Depends(get_db),
):
    c = db.query(Candidate).filter(Candidate.id == candidate_id, Candidate.org_id == ctx.org_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(c, field, val)
    db.commit()
    record_audit_log(db, ctx.org_id, "candidate.update", "candidate", c.id, user_id=ctx.user.id, details=payload.model_dump(exclude_unset=True))
    return {"id": c.id, "pipeline_stage": c.pipeline_stage}


@router.delete("/candidates/{candidate_id}")
def delete_candidate(
    candidate_id: str,
    ctx: AuthContext = Depends(require_permission("candidates:delete")),
    db: Session = Depends(get_db),
):
    c = db.query(Candidate).filter(Candidate.id == candidate_id, Candidate.org_id == ctx.org_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    db.delete(c)
    db.commit()
    record_audit_log(db, ctx.org_id, "candidate.delete", "candidate", candidate_id, user_id=ctx.user.id)
    return {"status": "deleted", "id": candidate_id}


@router.post("/resumes/upload", status_code=201)
async def upload_resume(
    file: UploadFile = File(...),
    project_id: Optional[str] = Form(default=None),
    candidate_id: Optional[str] = Form(default=None),
    ctx: AuthContext = Depends(require_permission("candidates:write")),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        file_type = validate_upload_file(file.filename or "resume.txt", len(content), max_mb=settings.MAX_UPLOAD_SIZE_MB)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if project_id:
        proj = db.query(Project).filter(Project.id == project_id, Project.org_id == ctx.org_id).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Target project not found in organisation.")

    content_hash = compute_sha256(content)
    dup_resume = (
        db.query(Resume)
        .filter(Resume.org_id == ctx.org_id, Resume.content_hash == content_hash)
        .first()
    )

    try:
        raw_pages = extract_pages_from_bytes(content, file_type)
        cleaned_pages, full_text, injection_warnings = clean_and_sanitize_pages(raw_pages)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Failed to parse document content: {exc}")

    # LLM-assisted structured extraction with Pydantic validation & deterministic fallback
    extracted_obj, trace = llm_service.generate_structured(
        db=db,
        org_id=ctx.org_id,
        task_name="candidate_analysis",
        system_prompt="Extract factual candidate profile details from the resume. Never invent missing information; list gaps in 'uncertainties'.",
        user_prompt=f"Filename: {file.filename}\n\nDocument text:\n{full_text[:6000]}",
        schema=ResumeExtractionOutput,
        deterministic_fallback=lambda: deterministic_parse_resume(full_text, file.filename or ""),
    )
    extracted = extracted_obj.model_dump()

    # Save file safely inside org-isolated upload directory
    org_dir = settings.upload_path / ctx.org_id
    org_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{content_hash[:12]}_{safe_filename(file.filename or 'resume')}"
    stored_path = org_dir / stored_name
    stored_path.write_bytes(content)

    # Resolve or create candidate (supports versioning if uploading updated resume)
    cand = None
    if candidate_id:
        cand = db.query(Candidate).filter(Candidate.id == candidate_id, Candidate.org_id == ctx.org_id).first()
    if not cand and extracted.get("email"):
        cand = db.query(Candidate).filter(Candidate.org_id == ctx.org_id, Candidate.email == extracted["email"]).first()

    if cand:
        prev_ver = (
            db.query(Resume)
            .filter(Resume.org_id == ctx.org_id, Resume.candidate_id == cand.id)
            .order_by(Resume.version.desc())
            .first()
        )
        next_ver = (prev_ver.version + 1) if prev_ver else 1
        # Merge extracted fields conservatively
        if extracted.get("skills"):
            cand.skills = list(dict.fromkeys((cand.skills or []) + extracted["skills"]))
        if extracted.get("current_title"):
            cand.current_title = extracted["current_title"]
        if extracted.get("years_experience"):
            cand.years_experience = extracted["years_experience"]
        if extracted.get("summary"):
            cand.summary = extracted["summary"]
        cand.uncertainties = extracted.get("uncertainties", [])
    else:
        next_ver = 1
        cand = Candidate(
            org_id=ctx.org_id,
            project_id=project_id,
            full_name=extracted.get("full_name") or "Unknown Candidate",
            email=extracted.get("email", ""),
            phone=extracted.get("phone", ""),
            location=extracted.get("location", ""),
            current_title=extracted.get("current_title", ""),
            years_experience=float(extracted.get("years_experience") or 0.0),
            pipeline_stage="new",
            summary=extracted.get("summary", ""),
            skills=extracted.get("skills", []),
            education=extracted.get("education", []),
            employment_history=extracted.get("employment_history", []),
            certifications=extracted.get("certifications", []),
            projects_list=extracted.get("projects", []),
            achievements=extracted.get("achievements", []),
            uncertainties=extracted.get("uncertainties", []),
            source="resume_upload",
            retention_until=datetime.now(timezone.utc) + timedelta(days=ctx.org.data_retention_days or 365),
        )
        db.add(cand)
        db.flush()

    resume = Resume(
        org_id=ctx.org_id,
        candidate_id=cand.id,
        filename=safe_filename(file.filename or "resume"),
        file_type=file_type,
        file_size_bytes=len(content),
        storage_path=str(stored_path),
        content_hash=content_hash,
        version=next_ver,
        is_duplicate=dup_resume is not None,
        duplicate_of_id=dup_resume.id if dup_resume else None,
        page_count=len(cleaned_pages),
        raw_text=full_text,
        page_texts=cleaned_pages,
        extracted_data=extracted,
        extraction_flags=extracted.get("uncertainties", []),
        injection_warnings=injection_warnings,
        processing_status="completed",
        uploaded_by=ctx.user.id,
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)

    # Index resume into RAG knowledge engine with page-level attribution
    doc = ingest_document(
        db=db,
        org_id=ctx.org_id,
        title=f"Resume: {cand.full_name} (v{next_ver})",
        filename=resume.filename,
        pages=cleaned_pages,
        doc_type="resume",
        project_id=cand.project_id,
        candidate_id=cand.id,
        metadata_json={"candidate_name": cand.full_name, "resume_version": next_ver},
        created_by=ctx.user.id,
    )

    record_audit_log(
        db, ctx.org_id, "resume.upload", "resume", resume.id, user_id=ctx.user.id,
        details={"candidate_id": cand.id, "file_type": file_type, "version": next_ver, "is_duplicate": resume.is_duplicate, "injection_warnings": len(injection_warnings)},
    )
    return {
        "candidate_id": cand.id,
        "candidate_name": cand.full_name,
        "resume_id": resume.id,
        "document_id": doc.id,
        "version": next_ver,
        "page_count": len(cleaned_pages),
        "is_duplicate": resume.is_duplicate,
        "injection_warnings": injection_warnings,
        "extracted": extracted,
        "llm_trace": trace,
    }
