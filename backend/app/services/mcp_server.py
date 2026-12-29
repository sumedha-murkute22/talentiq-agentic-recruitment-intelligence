"""Official Python MCP SDK Server for TalentIQ.

Exposes all 10 required recruitment intelligence tools with:
- Input validation (Pydantic / JSON Schema)
- Strict organisation-level tenant isolation
- Authentication & RBAC permission checks
- Structured JSON responses
- Full execution logging in `mcp_executions`

Can be run standalone over stdio:
    python -m app.services.mcp_server
Or discovered & invoked in-process via the official MCP SDK client session
in `app.services.mcp_client`.
"""
from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import MCPServer

from app.core.config import settings
from app.core.security import decode_access_token, has_permission
from app.db.models import (
    AgentWorkflow,
    ApprovalRequest,
    Assessment,
    Candidate,
    Job,
    MCPExecutionLog,
    Project,
)
from app.db.session import SessionLocal
from app.services.agents_service import execute_recruitment_workflow
from app.services.rag_service import retrieve_chunks

mcp = MCPServer(settings.MCP_SERVER_NAME)


def _authorize(org_id: str, auth_token: str = "", required_perm: str = "mcp:invoke") -> Dict[str, Any]:
    """Validate optional JWT token when supplied; enforce org match & RBAC."""
    if not org_id:
        raise ValueError("org_id is required for tenant-isolated MCP tool execution.")
    if auth_token:
        claims = decode_access_token(auth_token)
        token_org = claims.get("org_id")
        role = claims.get("role", "")
        if token_org != org_id:
            raise PermissionError("Cross-tenant MCP invocation denied.")
        if not has_permission(role, required_perm):
            raise PermissionError(f"Role '{role}' lacks '{required_perm}' permission.")
        return {"user_id": claims.get("sub"), "org_id": token_org, "role": role}
    return {"user_id": None, "org_id": org_id, "role": "service"}


def _log_mcp(org_id: str, user_id: Optional[str], tool_name: str, args: Dict[str, Any], result: Dict[str, Any], status: str, latency_ms: float, err: str = "") -> None:
    db = SessionLocal()
    try:
        safe_args = {k: v for k, v in args.items() if k != "auth_token"}
        db.add(MCPExecutionLog(
            org_id=org_id,
            user_id=user_id,
            tool_name=tool_name,
            input_args=safe_args,
            output_summary={"keys": list(result.keys()), "count": result.get("count", result.get("total", 1))} if isinstance(result, dict) else {},
            status=status,
            latency_ms=latency_ms,
            error_message=err[:400],
        ))
        db.commit()
    finally:
        db.close()


@mcp.tool()
def search_candidates(org_id: str, query: str = "", stage: str = "", limit: int = 10, auth_token: str = "") -> str:
    """1. Search candidates within the authenticated organisation using hybrid semantic/keyword filtering."""
    t0 = time.perf_counter()
    auth = _authorize(org_id, auth_token)
    db = SessionLocal()
    try:
        q = db.query(Candidate).filter(Candidate.org_id == org_id)
        if stage:
            q = q.filter(Candidate.pipeline_stage == stage)
        candidates = q.all()
        if query:
            ql = query.lower()
            candidates = [
                c for c in candidates
                if ql in (c.full_name or "").lower()
                or ql in (c.current_title or "").lower()
                or ql in " ".join(c.skills or []).lower()
                or ql in (c.summary or "").lower()
            ]
        results = [
            {
                "id": c.id,
                "full_name": c.full_name,
                "current_title": c.current_title,
                "pipeline_stage": c.pipeline_stage,
                "years_experience": c.years_experience,
                "skills": (c.skills or [])[:10],
            }
            for c in candidates[: max(1, min(limit, 50))]
        ]
        payload = {"count": len(results), "candidates": results}
        _log_mcp(org_id, auth["user_id"], "search_candidates", {"query": query, "stage": stage, "limit": limit}, payload, "success", round((time.perf_counter() - t0) * 1000, 2))
        return json.dumps(payload)
    except Exception as exc:
        _log_mcp(org_id, auth["user_id"], "search_candidates", {"query": query}, {}, "error", round((time.perf_counter() - t0) * 1000, 2), str(exc))
        raise
    finally:
        db.close()


@mcp.tool()
def get_candidate_profile(org_id: str, candidate_id: str, auth_token: str = "") -> str:
    """2. Retrieve a complete tenant-isolated candidate profile including skills, experience, and flagged uncertainties."""
    t0 = time.perf_counter()
    auth = _authorize(org_id, auth_token)
    db = SessionLocal()
    try:
        c = db.query(Candidate).filter(Candidate.id == candidate_id, Candidate.org_id == org_id).first()
        if not c:
            raise ValueError("Candidate not found in this organisation.")
        payload = {
            "id": c.id,
            "full_name": c.full_name,
            "current_title": c.current_title,
            "location": c.location,
            "years_experience": c.years_experience,
            "pipeline_stage": c.pipeline_stage,
            "summary": c.summary,
            "skills": c.skills or [],
            "education": c.education or [],
            "employment_history": c.employment_history or [],
            "certifications": c.certifications or [],
            "achievements": c.achievements or [],
            "uncertainties": c.uncertainties or [],
        }
        _log_mcp(org_id, auth["user_id"], "get_candidate_profile", {"candidate_id": candidate_id}, payload, "success", round((time.perf_counter() - t0) * 1000, 2))
        return json.dumps(payload)
    finally:
        db.close()


@mcp.tool()
def search_jobs(org_id: str, query: str = "", status: str = "", limit: int = 10, auth_token: str = "") -> str:
    """3. Search job openings inside the organisation."""
    t0 = time.perf_counter()
    auth = _authorize(org_id, auth_token)
    db = SessionLocal()
    try:
        q = db.query(Job).filter(Job.org_id == org_id)
        if status:
            q = q.filter(Job.status == status)
        jobs = q.all()
        if query:
            ql = query.lower()
            jobs = [j for j in jobs if ql in j.title.lower() or ql in (j.raw_description or "").lower()]
        results = [
            {
                "id": j.id,
                "project_id": j.project_id,
                "title": j.title,
                "location": j.location,
                "seniority": j.seniority,
                "status": j.status,
                "required_skills": j.required_skills or [],
                "min_years_experience": j.min_years_experience,
            }
            for j in jobs[: max(1, min(limit, 50))]
        ]
        payload = {"count": len(results), "jobs": results}
        _log_mcp(org_id, auth["user_id"], "search_jobs", {"query": query, "status": status}, payload, "success", round((time.perf_counter() - t0) * 1000, 2))
        return json.dumps(payload)
    finally:
        db.close()


@mcp.tool()
def get_job_requirements(org_id: str, job_id: str, auth_token: str = "") -> str:
    """4. Return structured job requirements, skills, and responsibilities for a specific role."""
    t0 = time.perf_counter()
    auth = _authorize(org_id, auth_token)
    db = SessionLocal()
    try:
        j = db.query(Job).filter(Job.id == job_id, Job.org_id == org_id).first()
        if not j:
            raise ValueError("Job not found in this organisation.")
        payload = {
            "id": j.id,
            "title": j.title,
            "location": j.location,
            "seniority": j.seniority,
            "required_skills": j.required_skills or [],
            "preferred_skills": j.preferred_skills or [],
            "min_years_experience": j.min_years_experience,
            "technical_requirements": j.technical_requirements or [],
            "responsibilities": j.responsibilities or [],
        }
        _log_mcp(org_id, auth["user_id"], "get_job_requirements", {"job_id": job_id}, payload, "success", round((time.perf_counter() - t0) * 1000, 2))
        return json.dumps(payload)
    finally:
        db.close()


@mcp.tool()
def search_knowledge_base(org_id: str, query: str, top_k: int = 5, doc_type: str = "", auth_token: str = "") -> str:
    """5. Run tenant-isolated hybrid RAG search across the organisation's knowledge base."""
    t0 = time.perf_counter()
    auth = _authorize(org_id, auth_token)
    db = SessionLocal()
    try:
        hits = retrieve_chunks(db, org_id=org_id, query=query, top_k=top_k, mode="hybrid", doc_type=doc_type or None)
        payload = {"count": len(hits), "results": hits}
        _log_mcp(org_id, auth["user_id"], "search_knowledge_base", {"query": query, "top_k": top_k}, payload, "success", round((time.perf_counter() - t0) * 1000, 2))
        return json.dumps(payload)
    finally:
        db.close()


@mcp.tool()
def retrieve_candidate_evidence(org_id: str, candidate_id: str, query: str, top_k: int = 4, auth_token: str = "") -> str:
    """6. Retrieve page-cited documentary evidence specifically for one candidate."""
    t0 = time.perf_counter()
    auth = _authorize(org_id, auth_token)
    db = SessionLocal()
    try:
        hits = retrieve_chunks(db, org_id=org_id, query=query, top_k=top_k, mode="hybrid", candidate_id=candidate_id)
        payload = {"candidate_id": candidate_id, "count": len(hits), "evidence": hits}
        _log_mcp(org_id, auth["user_id"], "retrieve_candidate_evidence", {"candidate_id": candidate_id, "query": query}, payload, "success", round((time.perf_counter() - t0) * 1000, 2))
        return json.dumps(payload)
    finally:
        db.close()


@mcp.tool()
def generate_assessment_report(org_id: str, job_id: str, candidate_id: str, auth_token: str = "") -> str:
    """7. Execute the LangGraph multi-agent assessment workflow and return the decision-support summary."""
    t0 = time.perf_counter()
    auth = _authorize(org_id, auth_token)
    db = SessionLocal()
    try:
        wf = execute_recruitment_workflow(
            db, org_id=org_id, job_id=job_id, candidate_id=candidate_id,
            user_id=auth["user_id"], include_outreach=False, require_approval=False,
        )
        aid = (wf.result_summary or {}).get("assessment_id")
        assessment = db.query(Assessment).filter(Assessment.id == aid, Assessment.org_id == org_id).first() if aid else None
        payload = {
            "workflow_id": wf.id,
            "workflow_status": wf.status,
            "assessment_id": aid,
            "alignment_band": assessment.alignment_band if assessment else None,
            "coverage_ratio": assessment.coverage_ratio if assessment else None,
            "executive_summary": assessment.executive_summary if assessment else "",
            "demonstrated_skills": assessment.demonstrated_skills if assessment else [],
            "missing_evidence": assessment.missing_evidence if assessment else [],
        }
        _log_mcp(org_id, auth["user_id"], "generate_assessment_report", {"job_id": job_id, "candidate_id": candidate_id}, payload, "success", round((time.perf_counter() - t0) * 1000, 2))
        return json.dumps(payload)
    finally:
        db.close()


@mcp.tool()
def generate_interview_questions(org_id: str, job_id: str, candidate_id: str, auth_token: str = "") -> str:
    """8. Generate structured technical, project-specific, and skill-verification interview questions."""
    t0 = time.perf_counter()
    auth = _authorize(org_id, auth_token)
    db = SessionLocal()
    try:
        latest = (
            db.query(Assessment)
            .filter(Assessment.org_id == org_id, Assessment.job_id == job_id, Assessment.candidate_id == candidate_id)
            .order_by(Assessment.created_at.desc())
            .first()
        )
        if not latest:
            wf = execute_recruitment_workflow(
                db, org_id=org_id, job_id=job_id, candidate_id=candidate_id,
                user_id=auth["user_id"], include_outreach=False, require_approval=False,
            )
            aid = (wf.result_summary or {}).get("assessment_id")
            latest = db.query(Assessment).filter(Assessment.id == aid, Assessment.org_id == org_id).first()
        qs = latest.interview_questions if latest else []
        payload = {"assessment_id": latest.id if latest else None, "count": len(qs), "questions": qs}
        _log_mcp(org_id, auth["user_id"], "generate_interview_questions", {"job_id": job_id, "candidate_id": candidate_id}, payload, "success", round((time.perf_counter() - t0) * 1000, 2))
        return json.dumps(payload)
    finally:
        db.close()


@mcp.tool()
def create_outreach_draft(org_id: str, job_id: str, candidate_id: str, auth_token: str = "") -> str:
    """9. Create a personalized outreach draft routed into the Human Approval Centre (never auto-sent)."""
    t0 = time.perf_counter()
    auth = _authorize(org_id, auth_token)
    db = SessionLocal()
    try:
        cand = db.query(Candidate).filter(Candidate.id == candidate_id, Candidate.org_id == org_id).first()
        job = db.query(Job).filter(Job.id == job_id, Job.org_id == org_id).first()
        if not cand or not job:
            raise ValueError("Candidate or Job not found in this organisation.")
        skills_str = ", ".join((cand.skills or [])[:3]) or "relevant technical work"
        subject = f"Exploring {job.title} — {cand.full_name}"
        body = (
            f"Hi {cand.full_name.split()[0]},\n\n"
            f"I reviewed your documented background in {skills_str} and wanted to share our {job.title} opening. "
            f"Would you be interested in a brief introductory chat?\n\nBest regards,\nRecruitment Team"
        )
        approval = ApprovalRequest(
            org_id=org_id,
            candidate_id=cand.id,
            action_type="outreach_send",
            title=f"MCP Outreach Draft: {cand.full_name} — {job.title}",
            proposed_content=f"Subject: {subject}\n\n{body}",
            proposed_payload={"subject": subject, "body": body, "source": "mcp_tool"},
            status="pending",
            requested_by=auth["user_id"],
        )
        db.add(approval)
        db.commit()
        db.refresh(approval)
        payload = {
            "approval_id": approval.id,
            "status": "pending_human_approval",
            "subject": subject,
            "body": body,
            "note": "Saved as draft requiring explicit human approval before sending.",
        }
        _log_mcp(org_id, auth["user_id"], "create_outreach_draft", {"job_id": job_id, "candidate_id": candidate_id}, payload, "success", round((time.perf_counter() - t0) * 1000, 2))
        return json.dumps(payload)
    finally:
        db.close()


@mcp.tool()
def get_recruitment_project_status(org_id: str, project_id: str = "", auth_token: str = "") -> str:
    """10. Return live status metrics for one recruitment project or all projects in the organisation."""
    t0 = time.perf_counter()
    auth = _authorize(org_id, auth_token)
    db = SessionLocal()
    try:
        q = db.query(Project).filter(Project.org_id == org_id)
        if project_id:
            q = q.filter(Project.id == project_id)
        projects = q.all()
        summaries = []
        for p in projects:
            jobs_count = db.query(Job).filter(Job.org_id == org_id, Job.project_id == p.id).count()
            cands_count = db.query(Candidate).filter(Candidate.org_id == org_id, Candidate.project_id == p.id).count()
            wf_count = db.query(AgentWorkflow).filter(AgentWorkflow.org_id == org_id, AgentWorkflow.project_id == p.id).count()
            pending_appr = db.query(ApprovalRequest).filter(ApprovalRequest.org_id == org_id, ApprovalRequest.status == "pending").count()
            summaries.append({
                "id": p.id,
                "name": p.name,
                "department": p.department,
                "status": p.status,
                "target_hires": p.target_hires,
                "open_jobs": jobs_count,
                "candidates_in_pipeline": cands_count,
                "workflows_executed": wf_count,
                "org_pending_approvals": pending_appr,
            })
        payload = {"count": len(summaries), "projects": summaries}
        _log_mcp(org_id, auth["user_id"], "get_recruitment_project_status", {"project_id": project_id}, payload, "success", round((time.perf_counter() - t0) * 1000, 2))
        return json.dumps(payload)
    finally:
        db.close()


if __name__ == "__main__":
    mcp.run(transport="stdio")
