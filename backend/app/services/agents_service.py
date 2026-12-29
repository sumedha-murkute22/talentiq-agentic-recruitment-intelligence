"""LangGraph 7-Agent Recruitment Intelligence Workflow Engine.

Orchestrates:
1. Job Analysis Agent
2. Candidate Analysis Agent
3. Knowledge Retrieval Agent
4. Assessment Agent (transparent, criterion-by-criterion, non-autonomous)
5. Interview Preparation Agent
6. Communication Agent (drafts only — never sends without approval)
7. Workflow Coordinator (LangGraph StateGraph with conditional routing,
   state checkpointing, human approval pause, and workflow resumption)
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, TypedDict

from sqlalchemy.orm import Session

from app.db.models import (
    AgentWorkflow,
    ApprovalRequest,
    Assessment,
    AssessmentEvidence,
    Candidate,
    Job,
    Resume,
    WorkflowLog,
)
from app.schemas.api import (
    AssessmentOutput,
    InterviewPrepOutput,
    JobAnalysisOutput,
    OutreachDraftOutput,
)
from app.services.document_service import deterministic_parse_job, extract_skills_from_text
from app.services.llm_service import llm_service
from app.services.rag_service import retrieve_chunks


class RecruitmentWorkflowState(TypedDict, total=False):
    workflow_id: str
    org_id: str
    project_id: Optional[str]
    job_id: str
    candidate_id: str
    user_id: Optional[str]
    include_outreach: bool
    require_approval: bool
    job_analysis: Dict[str, Any]
    candidate_profile: Dict[str, Any]
    retrieved_evidence: List[Dict[str, Any]]
    assessment: Dict[str, Any]
    interview_questions: List[Dict[str, Any]]
    outreach_draft: Dict[str, Any]
    assessment_id: Optional[str]
    approval_id: Optional[str]
    status: str
    current_step: str
    error_message: str
    llm_traces: List[Dict[str, Any]]


def _log_step(
    db: Session,
    org_id: str,
    workflow_id: str,
    agent_name: str,
    step_name: str,
    status: str,
    message: str,
    input_summary: Optional[Dict[str, Any]] = None,
    output_summary: Optional[Dict[str, Any]] = None,
    latency_ms: float = 0.0,
) -> None:
    log = WorkflowLog(
        org_id=org_id,
        workflow_id=workflow_id,
        agent_name=agent_name,
        step_name=step_name,
        status=status,
        message=message,
        input_summary=input_summary or {},
        output_summary=output_summary or {},
        latency_ms=latency_ms,
    )
    db.add(log)
    db.commit()


def _persist_checkpoint(db: Session, wf: AgentWorkflow, state: RecruitmentWorkflowState, step: str, status: str) -> None:
    wf.current_step = step
    wf.status = status
    wf.state_checkpoint = {
        k: v
        for k, v in state.items()
        if k in {
            "job_analysis",
            "candidate_profile",
            "assessment_id",
            "approval_id",
            "include_outreach",
            "require_approval",
            "current_step",
            "status",
            "llm_traces",
        }
    }
    wf.updated_at = datetime.now(timezone.utc)
    db.commit()


def _find_evidence_snippet(skill: str, chunks: List[Dict[str, Any]], raw_text: str, resume_name: str) -> Dict[str, Any]:
    s_low = skill.lower()
    for ch in chunks:
        content = ch.get("content", "")
        if s_low in content.lower():
            idx = content.lower().find(s_low)
            start = max(0, idx - 65)
            end = min(len(content), idx + 145)
            return {
                "found": True,
                "quote": content[start:end].replace("\n", " ").strip(),
                "source_document": ch.get("document_title", resume_name),
                "page_number": int(ch.get("page_number", 1)),
                "citation_id": ch.get("citation_id", ""),
            }
    if s_low in (raw_text or "").lower():
        idx = raw_text.lower().find(s_low)
        start = max(0, idx - 60)
        end = min(len(raw_text), idx + 140)
        return {
            "found": True,
            "quote": raw_text[start:end].replace("\n", " ").strip(),
            "source_document": resume_name or "Candidate Resume",
            "page_number": 1,
            "citation_id": "",
        }
    return {"found": False, "quote": "", "source_document": "", "page_number": 1, "citation_id": ""}


def _build_graph(db: Session):
    """Build the LangGraph StateGraph coordinating all 7 recruitment agents."""
    from langgraph.graph import END, StateGraph

    def node_job_analysis(state: RecruitmentWorkflowState) -> RecruitmentWorkflowState:
        t0 = time.perf_counter()
        job = db.query(Job).filter(Job.id == state["job_id"], Job.org_id == state["org_id"]).first()
        if not job:
            return {**state, "status": "failed", "error_message": "Job not found in organisation."}

        def _fallback():
            parsed = deterministic_parse_job(job.raw_description, job.title)
            if job.required_skills:
                parsed["required_skills"] = list(dict.fromkeys(job.required_skills))
            if job.preferred_skills:
                parsed["preferred_skills"] = list(dict.fromkeys(job.preferred_skills))
            if job.min_years_experience:
                parsed["min_years_experience"] = float(job.min_years_experience)
            return parsed

        result, trace = llm_service.generate_structured(
            db=db,
            org_id=state["org_id"],
            task_name="job_analysis",
            system_prompt="Extract required skills, preferred skills, experience, technical requirements, and responsibilities from this job description.",
            user_prompt=f"Job Title: {job.title}\n\nDescription:\n{job.raw_description[:4500]}",
            schema=JobAnalysisOutput,
            deterministic_fallback=_fallback,
        )
        analysis = result.model_dump()
        job.required_skills = analysis["required_skills"] or job.required_skills
        job.preferred_skills = analysis["preferred_skills"] or job.preferred_skills
        job.min_years_experience = analysis["min_years_experience"] or job.min_years_experience
        job.technical_requirements = analysis["technical_requirements"]
        job.responsibilities = analysis["responsibilities"]
        job.analysis_json = analysis
        job.analysis_status = "completed"
        db.commit()

        traces = list(state.get("llm_traces") or []) + [{"agent": "JobAnalysisAgent", **trace}]
        latency = round((time.perf_counter() - t0) * 1000, 2)
        _log_step(
            db, state["org_id"], state["workflow_id"],
            "Job Analysis Agent", "analyze_job_description", "completed",
            f"Extracted {len(analysis['required_skills'])} required and {len(analysis['preferred_skills'])} preferred skills for '{job.title}'.",
            {"job_id": job.id, "title": job.title},
            {"required_count": len(analysis["required_skills"]), "preferred_count": len(analysis["preferred_skills"]), "llm_status": trace["status"]},
            latency,
        )
        wf = db.query(AgentWorkflow).filter(AgentWorkflow.id == state["workflow_id"]).first()
        new_state: RecruitmentWorkflowState = {**state, "job_analysis": {**analysis, "title": job.title}, "llm_traces": traces, "current_step": "job_analysis_done"}
        if wf:
            _persist_checkpoint(db, wf, new_state, "job_analysis_done", "running")
        return new_state

    def node_candidate_analysis(state: RecruitmentWorkflowState) -> RecruitmentWorkflowState:
        t0 = time.perf_counter()
        cand = db.query(Candidate).filter(Candidate.id == state["candidate_id"], Candidate.org_id == state["org_id"]).first()
        if not cand:
            return {**state, "status": "failed", "error_message": "Candidate not found in organisation."}
        latest_resume = (
            db.query(Resume)
            .filter(Resume.candidate_id == cand.id, Resume.org_id == state["org_id"])
            .order_by(Resume.version.desc())
            .first()
        )
        raw_text = latest_resume.raw_text if latest_resume else ""
        detected_skills = list(dict.fromkeys((cand.skills or []) + extract_skills_from_text(raw_text)))
        if detected_skills != (cand.skills or []):
            cand.skills = detected_skills
            db.commit()

        profile = {
            "candidate_id": cand.id,
            "full_name": cand.full_name,
            "current_title": cand.current_title,
            "years_experience": cand.years_experience or 0.0,
            "skills": detected_skills,
            "summary": cand.summary or "",
            "employment_history": cand.employment_history or [],
            "projects": cand.projects_list or [],
            "achievements": cand.achievements or [],
            "certifications": cand.certifications or [],
            "uncertainties": cand.uncertainties or [],
            "resume_filename": latest_resume.filename if latest_resume else "Profile Record",
            "raw_text": raw_text[:6000],
        }
        latency = round((time.perf_counter() - t0) * 1000, 2)
        _log_step(
            db, state["org_id"], state["workflow_id"],
            "Candidate Analysis Agent", "analyze_candidate_profile", "completed",
            f"Compiled documented evidence for {cand.full_name} ({len(detected_skills)} verified skills, {len(profile['uncertainties'])} flagged gaps).",
            {"candidate_id": cand.id},
            {"skills_count": len(detected_skills), "uncertainties": len(profile["uncertainties"])},
            latency,
        )
        return {**state, "candidate_profile": profile, "current_step": "candidate_analysis_done"}

    def node_knowledge_retrieval(state: RecruitmentWorkflowState) -> RecruitmentWorkflowState:
        t0 = time.perf_counter()
        job_a = state.get("job_analysis") or {}
        query = f"{job_a.get('title', '')} {' '.join((job_a.get('required_skills') or [])[:10])} hiring rubric policy"

        cand_chunks = retrieve_chunks(
            db, org_id=state["org_id"], query=query, top_k=6, mode="hybrid",
            candidate_id=state["candidate_id"],
        )
        org_chunks = retrieve_chunks(
            db, org_id=state["org_id"], query=f"{job_a.get('title', '')} assessment rubric fairness policy",
            top_k=3, mode="hybrid", doc_type="policy",
        )
        combined = cand_chunks + [c for c in org_chunks if c["chunk_id"] not in {x["chunk_id"] for x in cand_chunks}]
        latency = round((time.perf_counter() - t0) * 1000, 2)
        _log_step(
            db, state["org_id"], state["workflow_id"],
            "Knowledge Retrieval Agent", "retrieve_hybrid_evidence", "completed",
            f"Retrieved {len(cand_chunks)} candidate chunks and {len(org_chunks)} policy/rubric chunks with citations.",
            {"query": query[:140]},
            {"chunks_retrieved": len(combined)},
            latency,
        )
        return {**state, "retrieved_evidence": combined, "current_step": "knowledge_retrieval_done"}

    def node_assessment(state: RecruitmentWorkflowState) -> RecruitmentWorkflowState:
        t0 = time.perf_counter()
        job_a = state.get("job_analysis") or {}
        profile = state.get("candidate_profile") or {}
        chunks = state.get("retrieved_evidence") or []
        req_skills = list(dict.fromkeys(job_a.get("required_skills") or []))
        pref_skills = list(dict.fromkeys(job_a.get("preferred_skills") or []))
        cand_skills_lower = {s.lower() for s in (profile.get("skills") or [])}
        raw_text = profile.get("raw_text", "")
        raw_low = raw_text.lower()
        resume_name = profile.get("resume_filename", "Resume")

        def _fallback():
            demonstrated, partial, unverified, missing = [], [], [], []
            breakdown = []
            for sk in req_skills:
                ev = _find_evidence_snippet(sk, chunks, raw_text, resume_name)
                if sk.lower() in cand_skills_lower and ev["found"]:
                    demonstrated.append(sk)
                    breakdown.append({
                        "criterion": f"Required Skill: {sk}",
                        "status": "demonstrated",
                        "evidence_quote": ev["quote"][:240],
                        "source_document": ev["source_document"],
                        "page_number": ev["page_number"],
                        "rationale": f"Documented directly in candidate materials ({ev['source_document']}, p.{ev['page_number']}).",
                    })
                elif sk.lower() in raw_low:
                    partial.append(sk)
                    breakdown.append({
                        "criterion": f"Required Skill: {sk}",
                        "status": "partial",
                        "evidence_quote": ev["quote"][:240],
                        "source_document": ev["source_document"] or resume_name,
                        "page_number": ev["page_number"],
                        "rationale": "Mentioned in text without strong structured context; recommend interview verification.",
                    })
                else:
                    missing.append(sk)
                    breakdown.append({
                        "criterion": f"Required Skill: {sk}",
                        "status": "missing",
                        "evidence_quote": "",
                        "source_document": "",
                        "page_number": 1,
                        "rationale": "No explicit evidence found in uploaded documents. Flagged as unverified — do not assume lack of capability.",
                    })
            for sk in pref_skills[:6]:
                ev = _find_evidence_snippet(sk, chunks, raw_text, resume_name)
                if sk.lower() in cand_skills_lower or ev["found"]:
                    demonstrated.append(f"{sk} (preferred)") if sk not in demonstrated else None
                    breakdown.append({
                        "criterion": f"Preferred Skill: {sk}",
                        "status": "demonstrated",
                        "evidence_quote": ev["quote"][:220],
                        "source_document": ev["source_document"] or resume_name,
                        "page_number": ev["page_number"],
                        "rationale": "Preferred requirement supported by documented evidence.",
                    })
                else:
                    unverified.append(f"{sk} (preferred)")

            min_yrs = float(job_a.get("min_years_experience") or 0)
            cand_yrs = float(profile.get("years_experience") or 0)
            if min_yrs > 0:
                if cand_yrs >= min_yrs:
                    exp_status = "demonstrated"
                    exp_rat = f"Documented {cand_yrs:g} yrs meets/exceeds {min_yrs:g}+ yrs guideline."
                elif cand_yrs > 0:
                    exp_status = "partial"
                    exp_rat = f"Documented {cand_yrs:g} yrs vs {min_yrs:g}+ yrs target; review scope and depth."
                else:
                    exp_status = "unverified"
                    exp_rat = "Total years of experience not explicitly stated in document."
                breakdown.append({
                    "criterion": f"Experience Guideline ({min_yrs:g}+ yrs)",
                    "status": exp_status,
                    "evidence_quote": f"{cand_yrs:g} years documented" if cand_yrs else "",
                    "source_document": resume_name,
                    "page_number": 1,
                    "rationale": exp_rat,
                })

            total_req = max(1, len(req_skills))
            ratio = (len([s for s in demonstrated if not s.endswith("(preferred)")]) + 0.5 * len(partial)) / total_req
            if ratio >= 0.72:
                band = "Strong Evidence"
            elif ratio >= 0.42:
                band = "Moderate Evidence"
            else:
                band = "Needs Human Review"

            rel_exp = [
                h.get("role_line", str(h)) if isinstance(h, dict) else str(h)
                for h in (profile.get("employment_history") or [])[:4]
            ]
            summary = (
                f"Evidence-based assessment for {profile.get('full_name', 'Candidate')} against '{job_a.get('title', 'Role')}': "
                f"{len([s for s in demonstrated if not s.endswith('(preferred)')])}/{len(req_skills)} required skills "
                f"have direct documentary evidence, {len(partial)} partially evidenced, and {len(missing)} require verification. "
                f"Human recruiter review is required before any hiring decision."
            )
            return {
                "executive_summary": summary,
                "alignment_band": band,
                "demonstrated_skills": demonstrated,
                "partially_demonstrated_skills": partial,
                "unverified_skills": unverified,
                "missing_evidence": missing,
                "relevant_experience": rel_exp,
                "criteria_breakdown": breakdown,
            }

        result, trace = llm_service.generate_structured(
            db=db,
            org_id=state["org_id"],
            task_name="assessment",
            system_prompt=(
                "Compare documented candidate evidence with job requirements. Produce a transparent, "
                "criterion-by-criterion decision-support assessment. Never autonomously reject a candidate "
                "or infer protected characteristics."
            ),
            user_prompt=(
                f"Job: {job_a.get('title')}\nRequired: {req_skills}\nPreferred: {pref_skills}\n"
                f"Candidate: {profile.get('full_name')}, Skills: {profile.get('skills')}, Exp: {profile.get('years_experience')} yrs\n"
                f"Evidence chunks: {[c['content'][:300] for c in chunks[:5]]}"
            ),
            schema=AssessmentOutput,
            deterministic_fallback=_fallback,
        )
        assessment_data = result.model_dump()
        traces = list(state.get("llm_traces") or []) + [{"agent": "AssessmentAgent", **trace}]
        latency = round((time.perf_counter() - t0) * 1000, 2)
        _log_step(
            db, state["org_id"], state["workflow_id"],
            "Assessment Agent", "compare_evidence_to_requirements", "completed",
            f"Generated criterion-by-criterion assessment ({assessment_data['alignment_band']}) with {len(assessment_data['criteria_breakdown'])} evaluated criteria.",
            {"required_skills": len(req_skills)},
            {"alignment_band": assessment_data["alignment_band"], "demonstrated": len(assessment_data["demonstrated_skills"]), "missing": len(assessment_data["missing_evidence"])},
            latency,
        )
        return {**state, "assessment": assessment_data, "llm_traces": traces, "current_step": "assessment_done"}

    def node_interview_prep(state: RecruitmentWorkflowState) -> RecruitmentWorkflowState:
        t0 = time.perf_counter()
        job_a = state.get("job_analysis") or {}
        profile = state.get("candidate_profile") or {}
        assess = state.get("assessment") or {}

        def _fallback():
            qs = []
            for sk in [s.replace(" (preferred)", "") for s in (assess.get("demonstrated_skills") or [])[:3]]:
                qs.append({
                    "category": "technical",
                    "skill_focus": sk,
                    "question": f"Walk us through a production system where you applied {sk}. What architectural trade-offs did you make and how did you measure reliability or performance?",
                    "expected_answer_indicators": [
                        f"Explains concrete hands-on design choices using {sk}",
                        "Quantifies outcomes, failure modes, or observability metrics",
                        "Articulates clear personal ownership vs team contributions",
                    ],
                })
            for sk in (assess.get("missing_evidence") or [])[:2]:
                qs.append({
                    "category": "skill_verification",
                    "skill_focus": sk,
                    "question": f"This role involves {sk}, which wasn't detailed in your resume. Share any direct or adjacent experience you have with {sk} or how you would ramp up on it quickly.",
                    "expected_answer_indicators": [
                        "Honest representation of prior exposure or transferable patterns",
                        "Structured learning and risk-mitigation approach",
                    ],
                })
            projects = profile.get("projects") or profile.get("achievements") or []
            if projects:
                p_desc = projects[0].get("description", str(projects[0])) if isinstance(projects[0], dict) else str(projects[0])
                qs.append({
                    "category": "project_specific",
                    "skill_focus": "Project Execution",
                    "question": f"Regarding your work: '{p_desc[:140]}' — what was the hardest technical bottleneck and how did you validate your solution?",
                    "expected_answer_indicators": [
                        "Describes measurable problem framing and debugging strategy",
                        "Demonstrates testing, iteration, and stakeholder alignment",
                    ],
                })
            else:
                qs.append({
                    "category": "project_specific",
                    "skill_focus": "System Reliability",
                    "question": f"If you joined as {job_a.get('title', 'an engineer')}, how would you design testing, evaluation, and monitoring for our core workflow in your first 60 days?",
                    "expected_answer_indicators": [
                        "Covers automated testing, metrics, and human-in-the-loop safeguards",
                        "Balances speed with maintainability",
                    ],
                })
            return {"questions": qs}

        result, trace = llm_service.generate_structured(
            db=db,
            org_id=state["org_id"],
            task_name="interview_prep",
            system_prompt="Generate structured, fair, job-relevant technical, project-specific, and skill-verification interview questions with expected answer indicators.",
            user_prompt=(
                f"Role: {job_a.get('title')}\nDemonstrated skills: {assess.get('demonstrated_skills')}\n"
                f"Unverified/Missing skills: {assess.get('missing_evidence')}\nCandidate projects: {profile.get('projects')}"
            ),
            schema=InterviewPrepOutput,
            deterministic_fallback=_fallback,
        )
        qs = [q.model_dump() for q in result.questions]
        traces = list(state.get("llm_traces") or []) + [{"agent": "InterviewPrepAgent", **trace}]
        latency = round((time.perf_counter() - t0) * 1000, 2)
        _log_step(
            db, state["org_id"], state["workflow_id"],
            "Interview Preparation Agent", "generate_interview_guide", "completed",
            f"Generated {len(qs)} structured interview questions with answer indicators.",
            {},
            {"question_count": len(qs)},
            latency,
        )
        return {**state, "interview_questions": qs, "llm_traces": traces, "current_step": "interview_prep_done"}

    def node_communication(state: RecruitmentWorkflowState) -> RecruitmentWorkflowState:
        t0 = time.perf_counter()
        job_a = state.get("job_analysis") or {}
        profile = state.get("candidate_profile") or {}
        assess = state.get("assessment") or {}
        demo_top = [s.replace(" (preferred)", "") for s in (assess.get("demonstrated_skills") or [])[:3]]

        def _fallback():
            name = (profile.get("full_name") or "there").split()[0]
            skills_line = ", ".join(demo_top) if demo_top else "relevant engineering and delivery"
            subject = f"Opportunity: {job_a.get('title', 'Engineering Role')} — connecting after reviewing your background"
            body = (
                f"Hi {name},\n\n"
                f"I hope you're doing well. After reviewing your documented experience with {skills_line}, "
                f"I thought you might find our {job_a.get('title', 'open role')} opportunity interesting.\n\n"
                f"We're looking for someone to help drive high-impact initiatives in this area, and I'd love to "
                f"share more about the team, scope, and technical roadmap. Would you be open to a brief 20-minute "
                f"introductory conversation this week?\n\n"
                f"Best regards,\nRecruitment Team\n"
                f"[DRAFT — Requires human recruiter approval prior to sending]"
            )
            follow_up = (
                f"Hi {name},\n\n"
                f"Just floating this back up in case you had a chance to look at our {job_a.get('title', 'role')} opening. "
                f"Happy to share additional details asynchronously if helpful.\n\nBest regards,\nRecruitment Team"
            )
            return {"subject": subject, "body": body, "follow_up_body": follow_up, "tone": "professional_warm"}

        result, trace = llm_service.generate_structured(
            db=db,
            org_id=state["org_id"],
            task_name="outreach",
            system_prompt="Draft personalized, respectful recruiter outreach. Never fabricate candidate accomplishments. Mark as draft pending human review.",
            user_prompt=f"Candidate: {profile.get('full_name')}\nRole: {job_a.get('title')}\nDocumented strengths: {demo_top}",
            schema=OutreachDraftOutput,
            deterministic_fallback=_fallback,
        )
        draft = result.model_dump()
        traces = list(state.get("llm_traces") or []) + [{"agent": "CommunicationAgent", **trace}]
        latency = round((time.perf_counter() - t0) * 1000, 2)
        _log_step(
            db, state["org_id"], state["workflow_id"],
            "Communication Agent", "draft_outreach", "completed",
            "Prepared personalized outreach & follow-up drafts (held for human approval; not sent).",
            {},
            {"subject": draft["subject"][:100]},
            latency,
        )
        return {**state, "outreach_draft": draft, "llm_traces": traces, "current_step": "communication_done"}

    def node_finalize_and_gate(state: RecruitmentWorkflowState) -> RecruitmentWorkflowState:
        t0 = time.perf_counter()
        assess_data = state.get("assessment") or {}
        job_a = state.get("job_analysis") or {}
        chunks = state.get("retrieved_evidence") or []
        req_count = max(1, len(job_a.get("required_skills") or []))
        demo_req = len([s for s in (assess_data.get("demonstrated_skills") or []) if not s.endswith("(preferred)")])
        part_req = len(assess_data.get("partially_demonstrated_skills") or [])
        coverage = round(min(1.0, (demo_req + 0.5 * part_req) / req_count), 3)

        citations = [
            {
                "citation_id": c["citation_id"],
                "document_id": c["document_id"],
                "document_title": c["document_title"],
                "page_number": c["page_number"],
                "snippet": c["content"][:220],
                "score": c["score"],
            }
            for c in chunks[:6]
        ]

        traces = state.get("llm_traces") or []
        models_used = sorted({t.get("model", "") for t in traces if t.get("model")})

        assessment = Assessment(
            org_id=state["org_id"],
            project_id=state.get("project_id"),
            job_id=state["job_id"],
            candidate_id=state["candidate_id"],
            workflow_id=state["workflow_id"],
            status="completed",
            alignment_band=assess_data.get("alignment_band", "Needs Human Review"),
            coverage_ratio=coverage,
            executive_summary=assess_data.get("executive_summary", ""),
            demonstrated_skills=assess_data.get("demonstrated_skills", []),
            partially_demonstrated_skills=assess_data.get("partially_demonstrated_skills", []),
            unverified_skills=assess_data.get("unverified_skills", []),
            missing_evidence=assess_data.get("missing_evidence", []),
            relevant_experience=assess_data.get("relevant_experience", []),
            interview_questions=state.get("interview_questions") or [],
            outreach_draft=state.get("outreach_draft") or {},
            criteria_breakdown=assess_data.get("criteria_breakdown", []),
            citations=citations,
            model_used=", ".join(models_used) or "talentiq-evidence-engine-v1",
            prompt_version="v1.0",
            created_by=state.get("user_id"),
        )
        db.add(assessment)
        db.flush()

        for cb in assess_data.get("criteria_breakdown", []):
            ev = AssessmentEvidence(
                org_id=state["org_id"],
                assessment_id=assessment.id,
                criterion=cb.get("criterion", "Criterion"),
                status=cb.get("status", "unverified"),
                quote=cb.get("evidence_quote", ""),
                source_document=cb.get("source_document", ""),
                page_number=int(cb.get("page_number", 1)),
                confidence=0.9 if cb.get("status") == "demonstrated" else (0.55 if cb.get("status") == "partial" else 0.0),
                rationale=cb.get("rationale", ""),
            )
            db.add(ev)

        # Update candidate stage to 'assessed' (never rejects automatically)
        cand = db.query(Candidate).filter(Candidate.id == state["candidate_id"], Candidate.org_id == state["org_id"]).first()
        if cand and cand.pipeline_stage in ("new", "screened"):
            cand.pipeline_stage = "assessed"

        approval_id = None
        final_status = "completed"
        final_step = "completed"

        if state.get("require_approval", True) and state.get("include_outreach", True):
            draft = state.get("outreach_draft") or {}
            approval = ApprovalRequest(
                org_id=state["org_id"],
                workflow_id=state["workflow_id"],
                assessment_id=assessment.id,
                candidate_id=state["candidate_id"],
                action_type="outreach_send",
                title=f"Approve outreach draft for {cand.full_name if cand else 'Candidate'} — {job_a.get('title', 'Role')}",
                proposed_content=f"Subject: {draft.get('subject', '')}\n\n{draft.get('body', '')}",
                proposed_payload={"subject": draft.get("subject", ""), "follow_up_body": draft.get("follow_up_body", "")},
                supporting_evidence=citations[:4],
                status="pending",
                requested_by=state.get("user_id"),
                revision_history=[
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "actor": "Workflow Coordinator",
                        "event": "created",
                        "note": "Workflow paused awaiting explicit human approval before sending outreach.",
                    }
                ],
            )
            db.add(approval)
            db.flush()
            approval_id = approval.id
            final_status = "awaiting_approval"
            final_step = "human_approval_gate"

        db.commit()

        wf = db.query(AgentWorkflow).filter(AgentWorkflow.id == state["workflow_id"]).first()
        if wf:
            wf.result_summary = {
                "assessment_id": assessment.id,
                "approval_id": approval_id,
                "alignment_band": assessment.alignment_band,
                "coverage_ratio": assessment.coverage_ratio,
                "citations_count": len(citations),
                "questions_count": len(state.get("interview_questions") or []),
                "paused_for_approval": final_status == "awaiting_approval",
            }
            if final_status == "completed":
                wf.completed_at = datetime.now(timezone.utc)
            _persist_checkpoint(
                db, wf,
                {**state, "assessment_id": assessment.id, "approval_id": approval_id, "status": final_status, "current_step": final_step},
                final_step,
                final_status,
            )

        latency = round((time.perf_counter() - t0) * 1000, 2)
        _log_step(
            db, state["org_id"], state["workflow_id"],
            "Workflow Coordinator", "persist_and_approval_gate", final_status,
            (
                "Saved assessment report and paused workflow at Human Approval Centre gate."
                if final_status == "awaiting_approval"
                else "Saved assessment report and completed workflow."
            ),
            {"assessment_id": assessment.id},
            {"approval_id": approval_id, "status": final_status},
            latency,
        )
        return {**state, "assessment_id": assessment.id, "approval_id": approval_id, "status": final_status, "current_step": final_step}

    def route_after_interview(state: RecruitmentWorkflowState) -> str:
        if state.get("status") == "failed":
            return "finalize"
        return "communication" if state.get("include_outreach", True) else "finalize"

    graph = StateGraph(RecruitmentWorkflowState)
    graph.add_node("job_analysis", node_job_analysis)
    graph.add_node("candidate_analysis", node_candidate_analysis)
    graph.add_node("knowledge_retrieval", node_knowledge_retrieval)
    graph.add_node("assessment", node_assessment)
    graph.add_node("interview_prep", node_interview_prep)
    graph.add_node("communication", node_communication)
    graph.add_node("finalize", node_finalize_and_gate)

    graph.set_entry_point("job_analysis")
    graph.add_edge("job_analysis", "candidate_analysis")
    graph.add_edge("candidate_analysis", "knowledge_retrieval")
    graph.add_edge("knowledge_retrieval", "assessment")
    graph.add_edge("assessment", "interview_prep")
    graph.add_conditional_edges(
        "interview_prep",
        route_after_interview,
        {"communication": "communication", "finalize": "finalize"},
    )
    graph.add_edge("communication", "finalize")
    graph.add_edge("finalize", END)

    return graph.compile()


def execute_recruitment_workflow(
    db: Session,
    org_id: str,
    job_id: str,
    candidate_id: str,
    project_id: Optional[str] = None,
    user_id: Optional[str] = None,
    include_outreach: bool = True,
    require_approval: bool = True,
) -> AgentWorkflow:
    wf = AgentWorkflow(
        org_id=org_id,
        project_id=project_id,
        job_id=job_id,
        candidate_id=candidate_id,
        workflow_type="full_candidate_assessment",
        status="running",
        current_step="initializing",
        started_by=user_id,
    )
    db.add(wf)
    db.commit()
    db.refresh(wf)

    initial_state: RecruitmentWorkflowState = {
        "workflow_id": wf.id,
        "org_id": org_id,
        "project_id": project_id,
        "job_id": job_id,
        "candidate_id": candidate_id,
        "user_id": user_id,
        "include_outreach": include_outreach,
        "require_approval": require_approval,
        "status": "running",
        "current_step": "initializing",
        "llm_traces": [],
    }

    try:
        app_graph = _build_graph(db)
        app_graph.invoke(initial_state)
    except Exception as exc:
        wf.status = "failed"
        wf.error_message = str(exc)[:500]
        wf.updated_at = datetime.now(timezone.utc)
        db.commit()
        _log_step(db, org_id, wf.id, "Workflow Coordinator", "error_recovery", "failed", f"Workflow failed: {exc}")

    db.refresh(wf)
    return wf


def resume_workflow_after_approval(
    db: Session,
    workflow_id: str,
    org_id: str,
    decision: str,
    reviewer_id: str,
    comment: str = "",
) -> Optional[AgentWorkflow]:
    """Resume a paused LangGraph workflow after explicit human approval/rejection."""
    wf = db.query(AgentWorkflow).filter(AgentWorkflow.id == workflow_id, AgentWorkflow.org_id == org_id).first()
    if not wf:
        return None
    if decision == "approve":
        wf.status = "completed"
        wf.current_step = "completed_after_approval"
        wf.completed_at = datetime.now(timezone.utc)
        summary = dict(wf.result_summary or {})
        summary["approval_outcome"] = "approved"
        summary["resumed_at"] = datetime.now(timezone.utc).isoformat()
        wf.result_summary = summary
        msg = f"Workflow resumed and completed following human approval. {comment}".strip()
        # Advance candidate stage to 'outreach' (never autonomous send without approval)
        if wf.candidate_id:
            cand = db.query(Candidate).filter(Candidate.id == wf.candidate_id, Candidate.org_id == org_id).first()
            if cand and cand.pipeline_stage in ("new", "screened", "assessed", "interview"):
                cand.pipeline_stage = "outreach"
    elif decision == "reject":
        wf.status = "rejected"
        wf.current_step = "halted_by_reviewer"
        wf.completed_at = datetime.now(timezone.utc)
        msg = f"Proposed action rejected by human reviewer. Workflow halted safely. {comment}".strip()
    else:
        wf.status = "awaiting_approval"
        wf.current_step = "revision_requested"
        msg = f"Revision requested by human reviewer. Workflow remains paused. {comment}".strip()

    wf.updated_at = datetime.now(timezone.utc)
    db.commit()
    _log_step(
        db, org_id, wf.id, "Workflow Coordinator", "resume_after_human_decision", wf.status, msg,
        {"decision": decision, "reviewer_id": reviewer_id},
        {"new_status": wf.status},
    )
    db.refresh(wf)
    return wf
