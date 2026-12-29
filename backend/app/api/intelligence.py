"""Knowledge Base, Semantic Search, RAG Q&A, Assessments, and LangGraph Workflow endpoints."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.core.logging import record_audit_log
from app.db.models import (
    AgentWorkflow,
    Assessment,
    AssessmentEvidence,
    Candidate,
    Document,
    Job,
    KnowledgeSource,
    WorkflowLog,
)
from app.db.session import get_db
from app.schemas.api import (
    KnowledgeDocumentCreate,
    RAGQueryRequest,
    SemanticSearchRequest,
    WorkflowRunRequest,
)
from app.services.agents_service import execute_recruitment_workflow
from app.services.llm_service import llm_service
from app.services.rag_service import ingest_document, retrieve_chunks, validate_citations

router = APIRouter(prefix="/api", tags=["AI Intelligence, RAG & Agents"])


# ---------- Knowledge Base & Search ----------

@router.get("/knowledge/documents")
def list_knowledge_documents(
    doc_type: Optional[str] = None,
    project_id: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("knowledge:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Document).filter(Document.org_id == ctx.org_id)
    if doc_type:
        q = q.filter(Document.doc_type == doc_type)
    if project_id:
        q = q.filter(Document.project_id == project_id)
    docs = q.order_by(Document.created_at.desc()).all()
    return {
        "items": [
            {
                "id": d.id,
                "title": d.title,
                "filename": d.filename,
                "doc_type": d.doc_type,
                "version": d.version,
                "chunk_count": d.chunk_count,
                "status": d.status,
                "project_id": d.project_id,
                "candidate_id": d.candidate_id,
                "injection_warnings": d.injection_warnings or [],
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in docs
        ],
        "total": len(docs),
    }


@router.post("/knowledge/documents", status_code=201)
def create_knowledge_document(
    payload: KnowledgeDocumentCreate,
    ctx: AuthContext = Depends(require_permission("knowledge:write")),
    db: Session = Depends(get_db),
):
    doc = ingest_document(
        db=db,
        org_id=ctx.org_id,
        title=payload.title.strip(),
        pages=[{"page": 1, "text": payload.content}],
        doc_type=payload.doc_type,
        project_id=payload.project_id,
        source_id=payload.source_id,
        metadata_json=payload.metadata_json,
        created_by=ctx.user.id,
    )
    record_audit_log(db, ctx.org_id, "knowledge.ingest", "document", doc.id, user_id=ctx.user.id, details={"title": doc.title, "version": doc.version, "chunks": doc.chunk_count})
    return {
        "id": doc.id,
        "title": doc.title,
        "version": doc.version,
        "chunk_count": doc.chunk_count,
        "injection_warnings": doc.injection_warnings or [],
        "status": doc.status,
    }


@router.get("/knowledge/sources")
def list_knowledge_sources(
    ctx: AuthContext = Depends(require_permission("knowledge:read")),
    db: Session = Depends(get_db),
):
    sources = db.query(KnowledgeSource).filter(KnowledgeSource.org_id == ctx.org_id).all()
    return {"items": [{"id": s.id, "name": s.name, "source_type": s.source_type, "description": s.description} for s in sources]}


@router.post("/search/semantic")
def semantic_search(
    payload: SemanticSearchRequest,
    ctx: AuthContext = Depends(require_permission("knowledge:read")),
    db: Session = Depends(get_db),
):
    results = retrieve_chunks(
        db=db,
        org_id=ctx.org_id,
        query=payload.query,
        top_k=payload.top_k,
        mode=payload.mode,
        project_id=payload.project_id,
        doc_type=payload.doc_type,
        candidate_id=payload.candidate_id,
    )
    return {"query": payload.query, "mode": payload.mode, "count": len(results), "results": results}


class _RAGAnswerSchema(BaseModel):
    answer: str
    supporting_points: list[str] = []
    missing_information: list[str] = []
    uncertainty_indicator: str = "medium"


@router.post("/rag/query")
def rag_query(
    payload: RAGQueryRequest,
    ctx: AuthContext = Depends(require_permission("knowledge:read")),
    db: Session = Depends(get_db),
):
    retrieved = retrieve_chunks(
        db=db,
        org_id=ctx.org_id,
        query=payload.question,
        top_k=payload.top_k,
        mode="hybrid",
        project_id=payload.project_id,
        candidate_id=payload.candidate_id,
        doc_type=payload.doc_type,
    )
    if not retrieved:
        return {
            "question": payload.question,
            "answer": "No supporting documents matched this query in your organisation's knowledge base.",
            "supporting_evidence": [],
            "citations": [],
            "citations_verified": True,
            "missing_information": ["No indexed documents matched the requested topic."],
            "uncertainty_indicator": "high",
            "llm_trace": {"provider": "deterministic_local", "status": "no_context"},
        }

    context_text = "\n\n".join(
        f"[{r['citation_id']}] ({r['document_title']}, p.{r['page_number']}): {r['content'][:500]}"
        for r in retrieved
    )

    def _fallback():
        top = retrieved[:3]
        points = [
            f"From '{r['document_title']}' (p.{r['page_number']}): {r['content'][:220].replace(chr(10), ' ').strip()}..."
            for r in top
        ]
        answer = (
            f"Based on {len(retrieved)} retrieved document chunks in your organisation's knowledge base "
            f"(top source: '{top[0]['document_title']}', p.{top[0]['page_number']}), here is the most relevant evidence:\n\n"
            + "\n".join(f"• {p}" for p in points)
        )
        missing = []
        if top[0]["score"] < 0.35:
            missing.append("Retrieval confidence is modest; consider uploading more specific documentation or widening filters.")
        return {
            "answer": answer,
            "supporting_points": points,
            "missing_information": missing,
            "uncertainty_indicator": "low" if top[0]["score"] >= 0.55 else ("medium" if top[0]["score"] >= 0.3 else "high"),
        }

    parsed, trace = llm_service.generate_structured(
        db=db,
        org_id=ctx.org_id,
        task_name="rag_synthesis",
        system_prompt="Answer strictly from the provided retrieved excerpts. Cite source IDs. State explicitly what is missing or uncertain.",
        user_prompt=f"Question: {payload.question}\n\nRetrieved Context:\n{context_text}",
        schema=_RAGAnswerSchema,
        deterministic_fallback=_fallback,
    )

    raw_citations = [
        {
            "citation_id": r["citation_id"],
            "document_id": r["document_id"],
            "document_title": r["document_title"],
            "doc_type": r["doc_type"],
            "doc_version": r["doc_version"],
            "page_number": r["page_number"],
            "section_title": r["section_title"],
            "score": r["score"],
            "snippet": r["content"][:260],
        }
        for r in retrieved
    ]
    verified_citations, all_ok = validate_citations(raw_citations, retrieved)

    return {
        "question": payload.question,
        "answer": parsed.answer,
        "supporting_evidence": parsed.supporting_points,
        "citations": verified_citations,
        "citations_verified": all_ok,
        "missing_information": parsed.missing_information,
        "uncertainty_indicator": parsed.uncertainty_indicator,
        "llm_trace": trace,
    }


# ---------- Assessments ----------

@router.get("/assessments")
def list_assessments(
    candidate_id: Optional[str] = None,
    job_id: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("candidates:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Assessment).filter(Assessment.org_id == ctx.org_id)
    if candidate_id:
        q = q.filter(Assessment.candidate_id == candidate_id)
    if job_id:
        q = q.filter(Assessment.job_id == job_id)
    rows = q.order_by(Assessment.created_at.desc()).all()
    cand_map = {c.id: c.full_name for c in db.query(Candidate).filter(Candidate.org_id == ctx.org_id).all()}
    job_map = {j.id: j.title for j in db.query(Job).filter(Job.org_id == ctx.org_id).all()}
    return {
        "items": [
            {
                "id": a.id,
                "candidate_id": a.candidate_id,
                "candidate_name": cand_map.get(a.candidate_id, "Unknown"),
                "job_id": a.job_id,
                "job_title": job_map.get(a.job_id, "Unknown"),
                "workflow_id": a.workflow_id,
                "alignment_band": a.alignment_band,
                "coverage_ratio": a.coverage_ratio,
                "executive_summary": a.executive_summary,
                "demonstrated_skills": a.demonstrated_skills or [],
                "partially_demonstrated_skills": a.partially_demonstrated_skills or [],
                "unverified_skills": a.unverified_skills or [],
                "missing_evidence": a.missing_evidence or [],
                "model_used": a.model_used,
                "prompt_version": a.prompt_version,
                "disclaimer": a.disclaimer,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in rows
        ],
        "total": len(rows),
    }


@router.get("/assessments/{assessment_id}")
def get_assessment(
    assessment_id: str,
    ctx: AuthContext = Depends(require_permission("candidates:read")),
    db: Session = Depends(get_db),
):
    a = db.query(Assessment).filter(Assessment.id == assessment_id, Assessment.org_id == ctx.org_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assessment not found.")
    cand = db.query(Candidate).filter(Candidate.id == a.candidate_id, Candidate.org_id == ctx.org_id).first()
    job = db.query(Job).filter(Job.id == a.job_id, Job.org_id == ctx.org_id).first()
    evidence = db.query(AssessmentEvidence).filter(AssessmentEvidence.assessment_id == a.id, AssessmentEvidence.org_id == ctx.org_id).all()
    return {
        "id": a.id,
        "candidate_id": a.candidate_id,
        "candidate_name": cand.full_name if cand else "",
        "job_id": a.job_id,
        "job_title": job.title if job else "",
        "workflow_id": a.workflow_id,
        "alignment_band": a.alignment_band,
        "coverage_ratio": a.coverage_ratio,
        "executive_summary": a.executive_summary,
        "demonstrated_skills": a.demonstrated_skills or [],
        "partially_demonstrated_skills": a.partially_demonstrated_skills or [],
        "unverified_skills": a.unverified_skills or [],
        "missing_evidence": a.missing_evidence or [],
        "relevant_experience": a.relevant_experience or [],
        "interview_questions": a.interview_questions or [],
        "outreach_draft": a.outreach_draft or {},
        "criteria_breakdown": a.criteria_breakdown or [],
        "citations": a.citations or [],
        "evidence_records": [
            {
                "criterion": e.criterion,
                "status": e.status,
                "quote": e.quote,
                "source_document": e.source_document,
                "page_number": e.page_number,
                "confidence": e.confidence,
                "rationale": e.rationale,
            }
            for e in evidence
        ],
        "model_used": a.model_used,
        "prompt_version": a.prompt_version,
        "disclaimer": a.disclaimer,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


# ---------- LangGraph Agent Workflows ----------

@router.post("/workflows/run", status_code=201)
def run_workflow(
    payload: WorkflowRunRequest,
    ctx: AuthContext = Depends(require_permission("workflows:run")),
    db: Session = Depends(get_db),
):
    job = db.query(Job).filter(Job.id == payload.job_id, Job.org_id == ctx.org_id).first()
    cand = db.query(Candidate).filter(Candidate.id == payload.candidate_id, Candidate.org_id == ctx.org_id).first()
    if not job or not cand:
        raise HTTPException(status_code=404, detail="Job or Candidate not found in your organisation.")

    wf = execute_recruitment_workflow(
        db=db,
        org_id=ctx.org_id,
        job_id=job.id,
        candidate_id=cand.id,
        project_id=payload.project_id or job.project_id,
        user_id=ctx.user.id,
        include_outreach=payload.include_outreach,
        require_approval=payload.require_approval,
    )
    record_audit_log(db, ctx.org_id, "workflow.run", "agent_workflow", wf.id, user_id=ctx.user.id, details={"job_id": job.id, "candidate_id": cand.id, "status": wf.status})
    return {
        "id": wf.id,
        "status": wf.status,
        "current_step": wf.current_step,
        "result_summary": wf.result_summary or {},
        "error_message": wf.error_message,
    }


@router.get("/workflows")
def list_workflows(
    status: Optional[str] = None,
    limit: int = Query(default=30, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("workflows:read")),
    db: Session = Depends(get_db),
):
    q = db.query(AgentWorkflow).filter(AgentWorkflow.org_id == ctx.org_id)
    if status:
        q = q.filter(AgentWorkflow.status == status)
    wfs = q.order_by(AgentWorkflow.started_at.desc()).limit(limit).all()
    cand_map = {c.id: c.full_name for c in db.query(Candidate).filter(Candidate.org_id == ctx.org_id).all()}
    job_map = {j.id: j.title for j in db.query(Job).filter(Job.org_id == ctx.org_id).all()}
    return {
        "items": [
            {
                "id": w.id,
                "workflow_type": w.workflow_type,
                "status": w.status,
                "current_step": w.current_step,
                "candidate_id": w.candidate_id,
                "candidate_name": cand_map.get(w.candidate_id, "—"),
                "job_id": w.job_id,
                "job_title": job_map.get(w.job_id, "—"),
                "result_summary": w.result_summary or {},
                "error_message": w.error_message,
                "started_at": w.started_at.isoformat() if w.started_at else None,
                "completed_at": w.completed_at.isoformat() if w.completed_at else None,
            }
            for w in wfs
        ],
        "total": len(wfs),
    }


@router.get("/workflows/{workflow_id}")
def get_workflow_detail(
    workflow_id: str,
    ctx: AuthContext = Depends(require_permission("workflows:read")),
    db: Session = Depends(get_db),
):
    w = db.query(AgentWorkflow).filter(AgentWorkflow.id == workflow_id, AgentWorkflow.org_id == ctx.org_id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    logs = (
        db.query(WorkflowLog)
        .filter(WorkflowLog.workflow_id == w.id, WorkflowLog.org_id == ctx.org_id)
        .order_by(WorkflowLog.created_at.asc())
        .all()
    )
    return {
        "id": w.id,
        "status": w.status,
        "current_step": w.current_step,
        "state_checkpoint": w.state_checkpoint or {},
        "result_summary": w.result_summary or {},
        "error_message": w.error_message,
        "started_at": w.started_at.isoformat() if w.started_at else None,
        "completed_at": w.completed_at.isoformat() if w.completed_at else None,
        "logs": [
            {
                "id": l.id,
                "agent_name": l.agent_name,
                "step_name": l.step_name,
                "status": l.status,
                "message": l.message,
                "input_summary": l.input_summary or {},
                "output_summary": l.output_summary or {},
                "latency_ms": l.latency_ms,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ],
    }
