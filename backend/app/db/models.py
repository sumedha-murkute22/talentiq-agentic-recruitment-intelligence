"""SQLAlchemy ORM models for TalentIQ.

Covers all 24 domain entities with strict organisation-level tenant isolation,
indexes, foreign keys, and migration compatibility with PostgreSQL + pgvector.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Organisation(Base):
    __tablename__ = "organisations"

    id = Column(String(36), primary_key=True, default=_uuid)
    name = Column(String(200), nullable=False)
    slug = Column(String(120), unique=True, nullable=False, index=True)
    industry = Column(String(120), default="Technology")
    plan = Column(String(60), default="enterprise_demo")
    data_retention_days = Column(Integer, default=365)
    settings_json = Column(JSON, default=dict)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    memberships = relationship("Membership", back_populates="organisation", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="organisation", cascade="all, delete-orphan")


class Role(Base):
    __tablename__ = "roles"

    id = Column(String(36), primary_key=True, default=_uuid)
    code = Column(String(60), unique=True, nullable=False, index=True)
    label = Column(String(120), nullable=False)
    description = Column(Text, default="")
    permissions = Column(JSON, default=list)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(200), nullable=False)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    last_login_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    memberships = relationship("Membership", back_populates="user", cascade="all, delete-orphan")


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "org_id", name="uq_user_org_membership"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(60), nullable=False, default="recruiter")
    is_default = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_utcnow)

    user = relationship("User", back_populates="memberships")
    organisation = relationship("Organisation", back_populates="memberships")


class Project(Base):
    __tablename__ = "projects"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    department = Column(String(120), default="Engineering")
    description = Column(Text, default="")
    status = Column(String(40), default="active", index=True)  # active, paused, completed, archived
    target_hires = Column(Integer, default=1)
    hiring_manager = Column(String(160), default="")
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    organisation = relationship("Organisation", back_populates="projects")
    jobs = relationship("Job", back_populates="project", cascade="all, delete-orphan")
    candidates = relationship("Candidate", back_populates="project")


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(220), nullable=False)
    location = Column(String(160), default="Remote / Hybrid")
    seniority = Column(String(80), default="Senior")
    status = Column(String(40), default="open", index=True)  # open, paused, closed
    raw_description = Column(Text, nullable=False)
    required_skills = Column(JSON, default=list)
    preferred_skills = Column(JSON, default=list)
    min_years_experience = Column(Float, default=0.0)
    technical_requirements = Column(JSON, default=list)
    responsibilities = Column(JSON, default=list)
    analysis_json = Column(JSON, default=dict)
    analysis_status = Column(String(40), default="pending")
    external_id = Column(String(120), nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    project = relationship("Project", back_populates="jobs")


class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    full_name = Column(String(200), nullable=False, index=True)
    email = Column(String(255), default="", index=True)
    phone = Column(String(80), default="")
    location = Column(String(160), default="")
    current_title = Column(String(200), default="")
    years_experience = Column(Float, default=0.0)
    pipeline_stage = Column(String(60), default="new", index=True)  # new, screened, assessed, interview, outreach, on_hold
    summary = Column(Text, default="")
    skills = Column(JSON, default=list)
    education = Column(JSON, default=list)
    employment_history = Column(JSON, default=list)
    certifications = Column(JSON, default=list)
    projects_list = Column(JSON, default=list)
    achievements = Column(JSON, default=list)
    uncertainties = Column(JSON, default=list)
    source = Column(String(80), default="resume_upload")
    external_id = Column(String(120), nullable=True)
    retention_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    project = relationship("Project", back_populates="candidates")
    resumes = relationship("Resume", back_populates="candidate", cascade="all, delete-orphan")
    assessments = relationship("Assessment", back_populates="candidate", cascade="all, delete-orphan")


class Resume(Base):
    __tablename__ = "resumes"
    __table_args__ = (Index("ix_resumes_org_hash", "org_id", "content_hash"),)

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    candidate_id = Column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(30), nullable=False)  # pdf, docx, txt
    file_size_bytes = Column(Integer, default=0)
    storage_path = Column(String(500), default="")
    content_hash = Column(String(64), nullable=False)
    version = Column(Integer, default=1)
    is_duplicate = Column(Boolean, default=False)
    duplicate_of_id = Column(String(36), nullable=True)
    page_count = Column(Integer, default=1)
    raw_text = Column(Text, default="")
    page_texts = Column(JSON, default=list)  # [{page: 1, text: "..."}]
    extracted_data = Column(JSON, default=dict)
    extraction_flags = Column(JSON, default=list)
    injection_warnings = Column(JSON, default=list)
    processing_status = Column(String(40), default="pending")  # pending, processing, completed, failed
    error_message = Column(Text, default="")
    uploaded_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    candidate = relationship("Candidate", back_populates="resumes")


class KnowledgeSource(Base):
    __tablename__ = "knowledge_sources"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    source_type = Column(String(60), default="policy")  # policy, rubric, handbook, job_guide, resume, notes
    description = Column(Text, default="")
    created_at = Column(DateTime, default=_utcnow)


class Document(Base):
    __tablename__ = "documents"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    source_id = Column(String(36), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True, index=True)
    candidate_id = Column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(255), nullable=False)
    filename = Column(String(255), default="")
    doc_type = Column(String(60), default="knowledge")  # resume, job_description, rubric, policy, notes
    version = Column(Integer, default=1)
    content_hash = Column(String(64), default="", index=True)
    raw_content = Column(Text, default="")
    metadata_json = Column(JSON, default=dict)
    injection_warnings = Column(JSON, default=list)
    chunk_count = Column(Integer, default=0)
    status = Column(String(40), default="indexed")
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    candidate_id = Column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), nullable=True, index=True)
    chunk_index = Column(Integer, default=0)
    page_number = Column(Integer, default=1)
    section_title = Column(String(160), default="")
    content = Column(Text, nullable=False)
    token_estimate = Column(Integer, default=0)
    metadata_json = Column(JSON, default=dict)
    created_at = Column(DateTime, default=_utcnow)

    document = relationship("Document", back_populates="chunks")
    embedding = relationship("Embedding", back_populates="chunk", uselist=False, cascade="all, delete-orphan")


class Embedding(Base):
    __tablename__ = "embeddings"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_id = Column(String(36), ForeignKey("document_chunks.id", ondelete="CASCADE"), nullable=False, unique=True)
    provider = Column(String(80), default="local_hashed_semantic")
    model_name = Column(String(120), default="talentiq-local-hash-v1")
    dimension = Column(Integer, default=256)
    vector_json = Column(JSON, nullable=False)  # Replace with pgvector Vector(N) on PostgreSQL
    created_at = Column(DateTime, default=_utcnow)

    chunk = relationship("DocumentChunk", back_populates="embedding")


class Assessment(Base):
    __tablename__ = "assessments"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    job_id = Column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    candidate_id = Column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False, index=True)
    workflow_id = Column(String(36), ForeignKey("agent_workflows.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(40), default="completed")  # draft, completed, reviewed
    alignment_band = Column(String(60), default="Needs Review")  # Strong Evidence, Moderate Evidence, Needs Review
    coverage_ratio = Column(Float, default=0.0)  # factual proportion of required skills with documented evidence
    executive_summary = Column(Text, default="")
    demonstrated_skills = Column(JSON, default=list)
    partially_demonstrated_skills = Column(JSON, default=list)
    unverified_skills = Column(JSON, default=list)
    missing_evidence = Column(JSON, default=list)
    relevant_experience = Column(JSON, default=list)
    interview_questions = Column(JSON, default=list)
    outreach_draft = Column(JSON, default=dict)
    criteria_breakdown = Column(JSON, default=list)
    citations = Column(JSON, default=list)
    model_used = Column(String(120), default="")
    prompt_version = Column(String(60), default="v1.0")
    disclaimer = Column(
        Text,
        default=(
            "Decision-support summary based strictly on documented evidence. "
            "Human review is required for all hiring decisions; no autonomous rejection is performed."
        ),
    )
    created_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=_utcnow)

    candidate = relationship("Candidate", back_populates="assessments")
    evidence_items = relationship("AssessmentEvidence", back_populates="assessment", cascade="all, delete-orphan")


class AssessmentEvidence(Base):
    __tablename__ = "assessment_evidence"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    assessment_id = Column(String(36), ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False, index=True)
    criterion = Column(String(200), nullable=False)
    status = Column(String(40), nullable=False)  # demonstrated, partial, unverified, missing
    quote = Column(Text, default="")
    source_document = Column(String(255), default="")
    page_number = Column(Integer, default=1)
    confidence = Column(Float, default=0.0)
    rationale = Column(Text, default="")
    created_at = Column(DateTime, default=_utcnow)

    assessment = relationship("Assessment", back_populates="evidence_items")


class AgentWorkflow(Base):
    __tablename__ = "agent_workflows"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    job_id = Column(String(36), ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True)
    candidate_id = Column(String(36), ForeignKey("candidates.id", ondelete="SET NULL"), nullable=True)
    workflow_type = Column(String(80), default="full_candidate_assessment")
    status = Column(String(40), default="pending", index=True)  # pending, running, awaiting_approval, completed, failed, rejected
    current_step = Column(String(80), default="start")
    state_checkpoint = Column(JSON, default=dict)
    result_summary = Column(JSON, default=dict)
    error_message = Column(Text, default="")
    retry_count = Column(Integer, default=0)
    started_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    started_at = Column(DateTime, default=_utcnow)
    completed_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    logs = relationship("WorkflowLog", back_populates="workflow", cascade="all, delete-orphan")


class WorkflowLog(Base):
    __tablename__ = "workflow_logs"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    workflow_id = Column(String(36), ForeignKey("agent_workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name = Column(String(120), nullable=False)
    step_name = Column(String(120), nullable=False)
    status = Column(String(40), default="completed")
    message = Column(Text, default="")
    input_summary = Column(JSON, default=dict)
    output_summary = Column(JSON, default=dict)
    latency_ms = Column(Float, default=0.0)
    created_at = Column(DateTime, default=_utcnow)

    workflow = relationship("AgentWorkflow", back_populates="logs")


class PromptVersion(Base):
    __tablename__ = "prompt_versions"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=True, index=True)
    task_name = Column(String(100), nullable=False, index=True)
    version = Column(String(40), nullable=False)
    system_prompt = Column(Text, nullable=False)
    user_template = Column(Text, default="")
    is_active = Column(Boolean, default=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=_utcnow)


class LLMRequestLog(Base):
    __tablename__ = "llm_requests"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    task_name = Column(String(100), nullable=False, index=True)
    provider = Column(String(60), nullable=False)
    model_name = Column(String(120), nullable=False)
    prompt_version = Column(String(40), default="v1.0")
    status = Column(String(40), default="success")  # success, fallback_no_key, error
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    estimated_cost_usd = Column(Float, default=0.0)
    latency_ms = Column(Float, default=0.0)
    schema_valid = Column(Boolean, default=True)
    error_message = Column(Text, default="")
    created_at = Column(DateTime, default=_utcnow)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    workflow_id = Column(String(36), ForeignKey("agent_workflows.id", ondelete="SET NULL"), nullable=True, index=True)
    assessment_id = Column(String(36), ForeignKey("assessments.id", ondelete="SET NULL"), nullable=True)
    candidate_id = Column(String(36), ForeignKey("candidates.id", ondelete="SET NULL"), nullable=True)
    action_type = Column(String(80), nullable=False)  # outreach_send, ats_sync, report_export, external_action
    title = Column(String(220), nullable=False)
    proposed_content = Column(Text, default="")
    proposed_payload = Column(JSON, default=dict)
    supporting_evidence = Column(JSON, default=list)
    status = Column(String(40), default="pending", index=True)  # pending, approved, rejected, revision_requested
    requested_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewer_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewer_comment = Column(Text, default="")
    revision_history = Column(JSON, default=list)
    reviewed_at = Column(DateTime, nullable=True)
    executed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class MCPExecutionLog(Base):
    __tablename__ = "mcp_executions"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    tool_name = Column(String(120), nullable=False, index=True)
    input_args = Column(JSON, default=dict)
    output_summary = Column(JSON, default=dict)
    status = Column(String(40), default="success")
    latency_ms = Column(Float, default=0.0)
    error_message = Column(Text, default="")
    created_at = Column(DateTime, default=_utcnow)


class ExternalIntegration(Base):
    __tablename__ = "external_integrations"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    provider = Column(String(80), nullable=False)  # mock_ats, microsoft_graph, greenhouse, lever, workday
    status = Column(String(40), default="connected")
    config_json = Column(JSON, default=dict)  # never stores plaintext secrets
    last_sync_at = Column(DateTime, nullable=True)
    sync_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(120), nullable=False, index=True)
    resource_type = Column(String(80), nullable=False)
    resource_id = Column(String(64), nullable=True)
    status = Column(String(40), default="success")
    details = Column(JSON, default=dict)
    ip_address = Column(String(80), nullable=True)
    created_at = Column(DateTime, default=_utcnow, index=True)


class EvaluationDataset(Base):
    __tablename__ = "evaluation_datasets"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, default="")
    cases = Column(JSON, default=list)  # Synthetic JDs, resumes, queries, ground-truth labels
    version = Column(String(40), default="1.0")
    created_at = Column(DateTime, default=_utcnow)


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id = Column(String(36), primary_key=True, default=_uuid)
    org_id = Column(String(36), ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True)
    dataset_id = Column(String(36), ForeignKey("evaluation_datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    run_label = Column(String(160), default="Baseline Run")
    model_name = Column(String(120), default="local_deterministic_baseline")
    prompt_version = Column(String(40), default="v1.0")
    metrics = Column(JSON, default=dict)
    case_results = Column(JSON, default=list)
    failures = Column(JSON, default=list)
    total_latency_ms = Column(Float, default=0.0)
    total_tokens = Column(Integer, default=0)
    estimated_cost_usd = Column(Float, default=0.0)
    created_at = Column(DateTime, default=_utcnow)
