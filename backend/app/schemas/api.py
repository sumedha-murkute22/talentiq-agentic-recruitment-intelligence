"""Pydantic request/response schemas and structured LLM output contracts."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------- Auth & Organisations ----------

class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    organisation_name: str = Field(min_length=2, max_length=180)
    industry: str = "Technology"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    org_id: Optional[str] = None


class CreateOrgRequest(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    industry: str = "Technology"


class SwitchOrgRequest(BaseModel):
    org_id: str


class InviteMemberRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    role: str = "recruiter"
    password: str = Field(default="ChangeMe123!", min_length=8)


class UserSummary(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    role_label: str
    org_id: str
    org_name: str
    permissions: List[str] = []


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserSummary
    organisations: List[Dict[str, Any]] = []


# ---------- Projects & Jobs ----------

class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    department: str = "Engineering"
    description: str = ""
    target_hires: int = Field(default=1, ge=1, le=500)
    hiring_manager: str = ""
    status: str = "active"


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    department: Optional[str] = None
    description: Optional[str] = None
    target_hires: Optional[int] = Field(default=None, ge=1, le=500)
    hiring_manager: Optional[str] = None
    status: Optional[str] = None


class JobCreate(BaseModel):
    project_id: str
    title: str = Field(min_length=2, max_length=220)
    location: str = "Remote / Hybrid"
    seniority: str = "Senior"
    raw_description: str = Field(min_length=20)
    required_skills: Optional[List[str]] = None
    preferred_skills: Optional[List[str]] = None
    min_years_experience: Optional[float] = None


class JobUpdate(BaseModel):
    title: Optional[str] = None
    location: Optional[str] = None
    seniority: Optional[str] = None
    status: Optional[str] = None
    raw_description: Optional[str] = None
    required_skills: Optional[List[str]] = None
    preferred_skills: Optional[List[str]] = None
    min_years_experience: Optional[float] = None


# ---------- Candidates ----------

class CandidateUpdate(BaseModel):
    pipeline_stage: Optional[str] = None
    project_id: Optional[str] = None
    summary: Optional[str] = None
    location: Optional[str] = None


# ---------- Structured LLM Output Schemas ----------

class JobAnalysisOutput(BaseModel):
    required_skills: List[str] = Field(default_factory=list)
    preferred_skills: List[str] = Field(default_factory=list)
    min_years_experience: float = 0.0
    technical_requirements: List[str] = Field(default_factory=list)
    responsibilities: List[str] = Field(default_factory=list)
    summary: str = ""


class ResumeExtractionOutput(BaseModel):
    full_name: str = "Unknown Candidate"
    email: str = ""
    phone: str = ""
    location: str = ""
    current_title: str = ""
    years_experience: float = 0.0
    summary: str = ""
    skills: List[str] = Field(default_factory=list)
    education: List[Dict[str, Any]] = Field(default_factory=list)
    employment_history: List[Dict[str, Any]] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    projects: List[Dict[str, Any]] = Field(default_factory=list)
    achievements: List[str] = Field(default_factory=list)
    uncertainties: List[str] = Field(default_factory=list)


class CriterionAssessment(BaseModel):
    criterion: str
    status: str  # demonstrated, partial, unverified, missing
    evidence_quote: str = ""
    source_document: str = ""
    page_number: int = 1
    rationale: str = ""


class AssessmentOutput(BaseModel):
    executive_summary: str
    alignment_band: str
    demonstrated_skills: List[str] = Field(default_factory=list)
    partially_demonstrated_skills: List[str] = Field(default_factory=list)
    unverified_skills: List[str] = Field(default_factory=list)
    missing_evidence: List[str] = Field(default_factory=list)
    relevant_experience: List[str] = Field(default_factory=list)
    criteria_breakdown: List[CriterionAssessment] = Field(default_factory=list)


class InterviewQuestionItem(BaseModel):
    category: str  # technical, project_specific, skill_verification
    skill_focus: str
    question: str
    expected_answer_indicators: List[str] = Field(default_factory=list)


class InterviewPrepOutput(BaseModel):
    questions: List[InterviewQuestionItem] = Field(default_factory=list)


class OutreachDraftOutput(BaseModel):
    subject: str
    body: str
    follow_up_body: str = ""
    tone: str = "professional_warm"


# ---------- Knowledge & RAG ----------

class KnowledgeDocumentCreate(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    content: str = Field(min_length=20)
    doc_type: str = "policy"
    project_id: Optional[str] = None
    source_id: Optional[str] = None
    metadata_json: Dict[str, Any] = Field(default_factory=dict)


class SemanticSearchRequest(BaseModel):
    query: str = Field(min_length=2)
    project_id: Optional[str] = None
    doc_type: Optional[str] = None
    candidate_id: Optional[str] = None
    top_k: int = Field(default=6, ge=1, le=25)
    mode: str = "hybrid"  # hybrid, semantic, keyword


class RAGQueryRequest(BaseModel):
    question: str = Field(min_length=3)
    project_id: Optional[str] = None
    candidate_id: Optional[str] = None
    doc_type: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=15)


# ---------- Workflows & Approvals ----------

class WorkflowRunRequest(BaseModel):
    job_id: str
    candidate_id: str
    project_id: Optional[str] = None
    include_outreach: bool = True
    require_approval: bool = True


class ApprovalDecisionRequest(BaseModel):
    decision: str  # approve, reject, request_revision
    comment: str = ""
    edited_content: Optional[str] = None
    resume_workflow: bool = True


# ---------- MCP & Integrations ----------

class MCPInvokeRequest(BaseModel):
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class IntegrationSyncRequest(BaseModel):
    integration_id: str
    direction: str = "push_candidate"
    candidate_id: Optional[str] = None
    job_id: Optional[str] = None
    approval_id: Optional[str] = None


class OrgSettingsUpdate(BaseModel):
    name: Optional[str] = None
    industry: Optional[str] = None
    data_retention_days: Optional[int] = Field(default=None, ge=30, le=3650)
    settings_json: Optional[Dict[str, Any]] = None


class EvalRunRequest(BaseModel):
    dataset_id: Optional[str] = None
    run_label: str = "Automated Evaluation Run"
    model_name: str = "local_hybrid_rag_v1"
    prompt_version: str = "v1.0"
