"""Dashboard, Human Approvals, MCP Tools, External Integrations, Evaluations, Monitoring, Audit & Settings."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_permission
from app.core.config import settings
from app.core.logging import record_audit_log
from app.core.security import create_access_token
from app.db.models import (
    AgentWorkflow,
    ApprovalRequest,
    Assessment,
    AuditLog,
    Candidate,
    Document,
    EvaluationDataset,
    EvaluationResult,
    ExternalIntegration,
    Job,
    LLMRequestLog,
    MCPExecutionLog,
    Project,
    User,
)
from app.db.session import get_db
from app.schemas.api import (
    ApprovalDecisionRequest,
    EvalRunRequest,
    IntegrationSyncRequest,
    MCPInvokeRequest,
    OrgSettingsUpdate,
)
from app.services.agents_service import resume_workflow_after_approval
from app.services.ats_integration import get_ats_adapter
from app.services.evaluation_service import ensure_default_dataset, run_evaluation
from app.services.llm_service import llm_service
from app.services.mcp_client import discover_mcp_tools, invoke_mcp_tool

router = APIRouter(prefix="/api", tags=["Governance, MCP, Evaluation & Monitoring"])


# ---------- Dashboard ----------

@router.get("/dashboard/summary")
def dashboard_summary(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    oid = ctx.org_id
    total_projects = db.query(Project).filter(Project.org_id == oid).count()
    total_candidates = db.query(Candidate).filter(Candidate.org_id == oid).count()
    active_jobs = db.query(Job).filter(Job.org_id == oid, Job.status == "open").count()
    total_assessments = db.query(Assessment).filter(Assessment.org_id == oid).count()
    pending_approvals = db.query(ApprovalRequest).filter(ApprovalRequest.org_id == oid, ApprovalRequest.status == "pending").count()
    total_docs = db.query(Document).filter(Document.org_id == oid).count()

    # Pipeline breakdown
    stages_raw = (
        db.query(Candidate.pipeline_stage, func.count(Candidate.id))
        .filter(Candidate.org_id == oid)
        .group_by(Candidate.pipeline_stage)
        .all()
    )
    pipeline = {s: c for s, c in stages_raw}

    # Workflow status breakdown
    wf_raw = (
        db.query(AgentWorkflow.status, func.count(AgentWorkflow.id))
        .filter(AgentWorkflow.org_id == oid)
        .group_by(AgentWorkflow.status)
        .all()
    )
    workflow_status = {s: c for s, c in wf_raw}

    # LLM usage stats
    llm_count = db.query(LLMRequestLog).filter(LLMRequestLog.org_id == oid).count()
    llm_tokens = db.query(func.coalesce(func.sum(LLMRequestLog.total_tokens), 0)).filter(LLMRequestLog.org_id == oid).scalar() or 0
    llm_cost = db.query(func.coalesce(func.sum(LLMRequestLog.estimated_cost_usd), 0.0)).filter(LLMRequestLog.org_id == oid).scalar() or 0.0

    # Latest evaluation summary
    latest_eval = (
        db.query(EvaluationResult)
        .filter(EvaluationResult.org_id == oid)
        .order_by(EvaluationResult.created_at.desc())
        .first()
    )

    # Recent activity
    recent_audits = (
        db.query(AuditLog)
        .filter(AuditLog.org_id == oid)
        .order_by(AuditLog.created_at.desc())
        .limit(8)
        .all()
    )

    # Pending assessments count (candidates without any assessment)
    assessed_ids = {a.candidate_id for a in db.query(Assessment.candidate_id).filter(Assessment.org_id == oid).all()}
    pending_assessments = db.query(Candidate).filter(Candidate.org_id == oid, ~Candidate.id.in_(assessed_ids)).count() if assessed_ids else total_candidates

    return {
        "kpis": {
            "total_projects": total_projects,
            "total_candidates": total_candidates,
            "active_jobs": active_jobs,
            "pending_assessments": pending_assessments,
            "completed_assessments": total_assessments,
            "pending_approvals": pending_approvals,
            "knowledge_documents": total_docs,
        },
        "pipeline": pipeline,
        "workflow_status": workflow_status,
        "ai_usage": {
            "total_requests": llm_count,
            "total_tokens": int(llm_tokens),
            "estimated_cost_usd": round(float(llm_cost), 6),
            "llm_mode": settings.llm_mode,
        },
        "latest_evaluation": {
            "id": latest_eval.id,
            "run_label": latest_eval.run_label,
            "metrics": latest_eval.metrics,
            "created_at": latest_eval.created_at.isoformat() if latest_eval.created_at else None,
        } if latest_eval else None,
        "recent_activity": [
            {
                "id": a.id,
                "action": a.action,
                "resource_type": a.resource_type,
                "status": a.status,
                "details": a.details or {},
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in recent_audits
        ],
    }


# ---------- Human Approval Centre ----------

@router.get("/approvals")
def list_approvals(
    status: Optional[str] = None,
    ctx: AuthContext = Depends(require_permission("approvals:read")),
    db: Session = Depends(get_db),
):
    q = db.query(ApprovalRequest).filter(ApprovalRequest.org_id == ctx.org_id)
    if status:
        q = q.filter(ApprovalRequest.status == status)
    rows = q.order_by(ApprovalRequest.created_at.desc()).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    cand_map = {c.id: c.full_name for c in db.query(Candidate).filter(Candidate.org_id == ctx.org_id).all()}
    return {
        "items": [
            {
                "id": r.id,
                "workflow_id": r.workflow_id,
                "assessment_id": r.assessment_id,
                "candidate_id": r.candidate_id,
                "candidate_name": cand_map.get(r.candidate_id, ""),
                "action_type": r.action_type,
                "title": r.title,
                "proposed_content": r.proposed_content,
                "proposed_payload": r.proposed_payload or {},
                "supporting_evidence": r.supporting_evidence or [],
                "status": r.status,
                "reviewer_id": r.reviewer_id,
                "reviewer_name": user_map.get(r.reviewer_id, ""),
                "reviewer_comment": r.reviewer_comment,
                "revision_history": r.revision_history or [],
                "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
                "executed_at": r.executed_at.isoformat() if r.executed_at else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
        "total": len(rows),
    }


@router.post("/approvals/{approval_id}/decide")
def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    ctx: AuthContext = Depends(require_permission("approvals:decide")),
    db: Session = Depends(get_db),
):
    req = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id, ApprovalRequest.org_id == ctx.org_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if payload.decision not in ("approve", "reject", "request_revision"):
        raise HTTPException(status_code=400, detail="Decision must be approve, reject, or request_revision.")

    now = datetime.now(timezone.utc)
    if payload.edited_content is not None and payload.edited_content.strip():
        req.proposed_content = payload.edited_content.strip()

    status_map = {
        "approve": "approved",
        "reject": "rejected",
        "request_revision": "revision_requested",
    }
    req.status = status_map[payload.decision]
    req.reviewer_id = ctx.user.id
    req.reviewer_comment = payload.comment
    req.reviewed_at = now
    if payload.decision == "approve":
        req.executed_at = now

    history = list(req.revision_history or [])
    history.append({
        "timestamp": now.isoformat(),
        "actor": ctx.user.full_name,
        "event": req.status,
        "note": payload.comment or f"Marked as {req.status}",
    })
    req.revision_history = history
    db.commit()

    resumed_wf = None
    if payload.resume_workflow and req.workflow_id:
        resumed_wf = resume_workflow_after_approval(
            db, req.workflow_id, ctx.org_id, payload.decision, ctx.user.id, payload.comment
        )

    record_audit_log(
        db, ctx.org_id, f"approval.{req.status}", "approval_request", req.id, user_id=ctx.user.id,
        details={"action_type": req.action_type, "workflow_id": req.workflow_id, "comment": payload.comment[:120]},
    )
    return {
        "id": req.id,
        "status": req.status,
        "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
        "workflow_status": resumed_wf.status if resumed_wf else None,
    }


# ---------- MCP Server & Client ----------

@router.get("/mcp/tools")
async def list_mcp_tools(ctx: AuthContext = Depends(get_auth_context)):
    tools = await discover_mcp_tools()
    return {"server_name": settings.MCP_SERVER_NAME, "tool_count": len(tools), "tools": tools}


@router.post("/mcp/invoke")
async def call_mcp_tool(
    payload: MCPInvokeRequest,
    ctx: AuthContext = Depends(require_permission("mcp:invoke")),
):
    token, _, _ = create_access_token(ctx.user.id, ctx.org_id, ctx.role)
    args = dict(payload.arguments or {})
    args["org_id"] = ctx.org_id
    args["auth_token"] = token
    try:
        output = await invoke_mcp_tool(payload.tool_name, args)
        return output
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"MCP tool invocation failed: {exc}")


@router.get("/mcp/logs")
def list_mcp_logs(
    limit: int = Query(default=40, ge=1, le=200),
    ctx: AuthContext = Depends(require_permission("monitoring:read")),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(MCPExecutionLog)
        .filter(MCPExecutionLog.org_id == ctx.org_id)
        .order_by(MCPExecutionLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": l.id,
                "tool_name": l.tool_name,
                "input_args": l.input_args or {},
                "output_summary": l.output_summary or {},
                "status": l.status,
                "latency_ms": l.latency_ms,
                "error_message": l.error_message,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ],
        "total": len(logs),
    }


# ---------- External ATS / CRM Integrations ----------

@router.get("/integrations")
def list_integrations(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    items = db.query(ExternalIntegration).filter(ExternalIntegration.org_id == ctx.org_id).all()
    ms_health = get_ats_adapter("microsoft_graph").health_check()
    mock_health = get_ats_adapter("mock_ats").health_check()
    return {
        "items": [
            {
                "id": i.id,
                "name": i.name,
                "provider": i.provider,
                "status": i.status,
                "sync_count": i.sync_count,
                "last_sync_at": i.last_sync_at.isoformat() if i.last_sync_at else None,
                "config_json": i.config_json or {},
            }
            for i in items
        ],
        "adapters_health": [mock_health, ms_health],
    }


@router.post("/integrations/sync")
def sync_integration(
    payload: IntegrationSyncRequest,
    ctx: AuthContext = Depends(require_permission("mcp:invoke")),
    db: Session = Depends(get_db),
):
    integ = db.query(ExternalIntegration).filter(ExternalIntegration.id == payload.integration_id, ExternalIntegration.org_id == ctx.org_id).first()
    if not integ:
        raise HTTPException(status_code=404, detail="Integration not found.")

    adapter = get_ats_adapter(integ.provider)
    if payload.direction == "pull_jobs":
        reqs = adapter.fetch_open_requisitions()
        integ.last_sync_at = datetime.now(timezone.utc)
        integ.sync_count = (integ.sync_count or 0) + 1
        db.commit()
        return {"status": "pulled", "requisitions": reqs}

    if not payload.candidate_id:
        raise HTTPException(status_code=400, detail="candidate_id required for push_candidate sync.")
    cand = db.query(Candidate).filter(Candidate.id == payload.candidate_id, Candidate.org_id == ctx.org_id).first()
    if not cand:
        raise HTTPException(status_code=404, detail="Candidate not found.")
    job = db.query(Job).filter(Job.id == payload.job_id, Job.org_id == ctx.org_id).first() if payload.job_id else None

    result = adapter.push_candidate(
        {"id": cand.id, "full_name": cand.full_name, "pipeline_stage": cand.pipeline_stage, "skills": cand.skills or []},
        {"id": job.id, "title": job.title} if job else None,
    )
    cand.external_id = result.get("external_candidate_id")
    integ.last_sync_at = datetime.now(timezone.utc)
    integ.sync_count = (integ.sync_count or 0) + 1
    db.commit()
    record_audit_log(db, ctx.org_id, "integration.sync", "external_integration", integ.id, user_id=ctx.user.id, details={"provider": integ.provider, "candidate_id": cand.id})
    return result


# ---------- Evaluations ----------

@router.get("/evaluations")
def list_evaluations(
    ctx: AuthContext = Depends(require_permission("evals:read")),
    db: Session = Depends(get_db),
):
    datasets = db.query(EvaluationDataset).filter(EvaluationDataset.org_id == ctx.org_id).all()
    results = (
        db.query(EvaluationResult)
        .filter(EvaluationResult.org_id == ctx.org_id)
        .order_by(EvaluationResult.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        "datasets": [{"id": d.id, "name": d.name, "description": d.description, "version": d.version, "case_count": len(d.cases or [])} for d in datasets],
        "results": [
            {
                "id": r.id,
                "dataset_id": r.dataset_id,
                "run_label": r.run_label,
                "model_name": r.model_name,
                "prompt_version": r.prompt_version,
                "metrics": r.metrics or {},
                "case_results": r.case_results or [],
                "failures": r.failures or [],
                "total_latency_ms": r.total_latency_ms,
                "total_tokens": r.total_tokens,
                "estimated_cost_usd": r.estimated_cost_usd,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in results
        ],
    }


@router.post("/evaluations/run", status_code=201)
def trigger_evaluation(
    payload: EvalRunRequest,
    ctx: AuthContext = Depends(require_permission("evals:run")),
    db: Session = Depends(get_db),
):
    if payload.dataset_id:
        ds = db.query(EvaluationDataset).filter(EvaluationDataset.id == payload.dataset_id, EvaluationDataset.org_id == ctx.org_id).first()
        if not ds:
            raise HTTPException(status_code=404, detail="Evaluation dataset not found.")
    else:
        ds = ensure_default_dataset(db, ctx.org_id)

    res = run_evaluation(
        db=db,
        org_id=ctx.org_id,
        dataset=ds,
        run_label=payload.run_label,
        model_name=payload.model_name,
        prompt_version=payload.prompt_version,
    )
    record_audit_log(db, ctx.org_id, "evaluation.run", "evaluation_result", res.id, user_id=ctx.user.id, details={"pass_rate": res.metrics.get("pass_rate")})
    return {
        "id": res.id,
        "run_label": res.run_label,
        "metrics": res.metrics,
        "case_results": res.case_results,
        "failures": res.failures,
        "total_latency_ms": res.total_latency_ms,
    }


# ---------- Monitoring & Audit Logs ----------

@router.get("/monitoring/usage")
def monitoring_usage(
    ctx: AuthContext = Depends(require_permission("monitoring:read")),
    db: Session = Depends(get_db),
):
    oid = ctx.org_id
    logs = (
        db.query(LLMRequestLog)
        .filter(LLMRequestLog.org_id == oid)
        .order_by(LLMRequestLog.created_at.desc())
        .limit(50)
        .all()
    )
    by_task = {}
    for l in logs:
        entry = by_task.setdefault(l.task_name, {"requests": 0, "tokens": 0, "cost_usd": 0.0, "avg_latency_ms": 0.0})
        entry["requests"] += 1
        entry["tokens"] += l.total_tokens or 0
        entry["cost_usd"] = round(entry["cost_usd"] + (l.estimated_cost_usd or 0.0), 6)
        entry["avg_latency_ms"] += l.latency_ms or 0.0
    for task, entry in by_task.items():
        entry["avg_latency_ms"] = round(entry["avg_latency_ms"] / max(1, entry["requests"]), 2)

    total_mcp = db.query(MCPExecutionLog).filter(MCPExecutionLog.org_id == oid).count()
    total_wf = db.query(AgentWorkflow).filter(AgentWorkflow.org_id == oid).count()

    return {
        "llm_status": llm_service.get_status(),
        "summary": {
            "total_llm_requests": len(logs),
            "total_tokens": sum(l.total_tokens or 0 for l in logs),
            "total_cost_usd": round(sum(l.estimated_cost_usd or 0.0 for l in logs), 6),
            "avg_latency_ms": round(sum(l.latency_ms or 0.0 for l in logs) / max(1, len(logs)), 2),
            "total_mcp_calls": total_mcp,
            "total_workflows": total_wf,
        },
        "by_task": by_task,
        "recent_llm_requests": [
            {
                "id": l.id,
                "task_name": l.task_name,
                "provider": l.provider,
                "model_name": l.model_name,
                "prompt_version": l.prompt_version,
                "status": l.status,
                "total_tokens": l.total_tokens,
                "estimated_cost_usd": l.estimated_cost_usd,
                "latency_ms": l.latency_ms,
                "schema_valid": l.schema_valid,
                "error_message": l.error_message,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs[:25]
        ],
    }


@router.get("/audit-logs")
def list_audit_logs(
    action: Optional[str] = None,
    limit: int = Query(default=60, ge=1, le=200),
    ctx: AuthContext = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog).filter(AuditLog.org_id == ctx.org_id)
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action}%"))
    logs = q.order_by(AuditLog.created_at.desc()).limit(limit).all()
    user_map = {u.id: u.email for u in db.query(User).all()}
    return {
        "items": [
            {
                "id": l.id,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "status": l.status,
                "actor_email": user_map.get(l.user_id, "system"),
                "details": l.details or {},
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ],
        "total": len(logs),
    }


# ---------- Settings ----------

@router.get("/settings")
def get_settings_view(ctx: AuthContext = Depends(get_auth_context)):
    return {
        "organisation": {
            "id": ctx.org.id,
            "name": ctx.org.name,
            "slug": ctx.org.slug,
            "industry": ctx.org.industry,
            "plan": ctx.org.plan,
            "data_retention_days": ctx.org.data_retention_days,
            "settings_json": ctx.org.settings_json or {},
        },
        "llm": llm_service.get_status(),
        "embeddings": {
            "provider": settings.EMBEDDING_PROVIDER,
            "dimension": settings.EMBEDDING_DIMENSION,
            "offline": True,
        },
        "mcp": {
            "server_name": settings.MCP_SERVER_NAME,
            "transport": settings.MCP_SERVER_TRANSPORT,
        },
        "database_dialect": "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "postgresql",
    }


@router.put("/settings")
def update_settings(
    payload: OrgSettingsUpdate,
    ctx: AuthContext = Depends(require_permission("settings:manage")),
    db: Session = Depends(get_db),
):
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(ctx.org, field, val)
    db.commit()
    record_audit_log(db, ctx.org_id, "org.settings_update", "organisation", ctx.org_id, user_id=ctx.user.id)
    return {"status": "updated", "organisation": {"id": ctx.org.id, "name": ctx.org.name, "industry": ctx.org.industry, "data_retention_days": ctx.org.data_retention_days}}
