"""Synthetic enterprise demo data seeding for TalentIQ.

Creates a realistic, completely synthetic organisation ("Acme AI Labs") with:
- 4 role accounts (Org Admin, Recruitment Manager, Recruiter, Reviewer)
- 2 recruitment projects & 3 open jobs
- 4 synthetic candidates with versioned indexed resumes
- Knowledge base policies & technical rubric documents
- Prompt versions & default Mock ATS integration
- 1 executed LangGraph assessment workflow paused at Human Approval Centre
- 1 baseline evaluation dataset & run
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.logging import record_audit_log
from app.core.security import (
    ROLE_LABELS,
    ROLE_ORG_ADMIN,
    ROLE_PERMISSIONS,
    ROLE_RECRUITER,
    ROLE_RECRUITMENT_MANAGER,
    ROLE_REVIEWER,
    hash_password,
)
from app.db.models import (
    Candidate,
    ExternalIntegration,
    Job,
    KnowledgeSource,
    Membership,
    Organisation,
    Project,
    PromptVersion,
    Resume,
    Role,
    User,
)
from app.services.agents_service import execute_recruitment_workflow
from app.services.document_service import deterministic_parse_job, deterministic_parse_resume
from app.services.evaluation_service import ensure_default_dataset, run_evaluation
from app.services.rag_service import ingest_document

DEMO_ADMIN_EMAIL = "admin@talentiq.demo"
DEMO_PASSWORD = "TalentIQ!2026"


def seed_demo_data(db: Session) -> None:
    # Ensure role definitions exist
    for code, label in ROLE_LABELS.items():
        if not db.query(Role).filter(Role.code == code).first():
            db.add(Role(code=code, label=label, description=f"{label} role", permissions=ROLE_PERMISSIONS[code]))
    db.commit()

    # Check if demo org already seeded
    if db.query(Organisation).filter(Organisation.slug == "acme-ai-labs").first():
        return

    org = Organisation(
        name="Acme AI Labs",
        slug="acme-ai-labs",
        industry="Enterprise AI & Cloud Software",
        plan="enterprise_demo",
        data_retention_days=365,
        settings_json={"require_human_approval": True, "fairness_guardrails": True, "synthetic_demo": True},
    )
    db.add(org)
    db.flush()

    # Users across all 4 RBAC roles
    demo_users = [
        (DEMO_ADMIN_EMAIL, "Priya Sharma", ROLE_ORG_ADMIN),
        ("manager@talentiq.demo", "David Miller", ROLE_RECRUITMENT_MANAGER),
        ("recruiter@talentiq.demo", "Sofia Alvarez", ROLE_RECRUITER),
        ("reviewer@talentiq.demo", "Liam O'Connor", ROLE_REVIEWER),
    ]
    admin_user = None
    for email, name, role in demo_users:
        u = User(email=email, full_name=name, password_hash=hash_password(DEMO_PASSWORD))
        db.add(u)
        db.flush()
        db.add(Membership(user_id=u.id, org_id=org.id, role=role, is_default=True))
        if role == ROLE_ORG_ADMIN:
            admin_user = u

    # Prompt versions
    for task, prompt in [
        ("job_analysis", "Extract factual required skills, preferred skills, experience, and responsibilities."),
        ("candidate_analysis", "Extract documented candidate experience without inventing facts."),
        ("assessment", "Evaluate candidate evidence transparently against job criteria; never autonomously reject."),
        ("interview_prep", "Generate fair, job-relevant technical and skill-verification questions."),
        ("outreach", "Draft respectful personalized outreach held for human recruiter approval."),
    ]:
        db.add(PromptVersion(org_id=org.id, task_name=task, version="v1.0", system_prompt=prompt, is_active=True, notes="Initial enterprise baseline"))

    # Knowledge sources & policy documents
    src_policy = KnowledgeSource(org_id=org.id, name="Hiring Governance & Fairness Policies", source_type="policy", description="Mandatory human-in-the-loop and decision-support rules.")
    src_rubric = KnowledgeSource(org_id=org.id, name="Engineering Interview Rubrics", source_type="rubric", description="Structured criteria for AI, Backend, and Full-Stack roles.")
    db.add_all([src_policy, src_rubric])
    db.flush()

    ingest_document(
        db, org.id,
        title="Responsible AI Recruitment & Fairness Policy",
        pages=[{
            "page": 1,
            "text": (
                "POLICY OVERVIEW\n"
                "TalentIQ operates strictly as a recruitment decision-support platform. "
                "No candidate may ever be autonomously rejected by an AI agent or automated workflow. "
                "Protected characteristics including race, gender, age, religion, disability, or national origin "
                "must never be inferred, scored, or referenced in hiring assessments.\n\n"
                "HUMAN APPROVAL REQUIREMENTS\n"
                "All candidate outreach emails, external ATS synchronization pushes, and sensitive assessment exports "
                "require explicit review and approval from a qualified human recruiter or hiring manager inside the "
                "Human Approval Centre before execution.\n\n"
                "EVIDENCE ATTRIBUTION\n"
                "Every assessment criterion must reference verifiable documentary evidence with source document and page number. "
                "Unmentioned skills must be labeled as unverified or missing evidence, never assumed lacking."
            ),
        }],
        doc_type="policy", source_id=src_policy.id, created_by=admin_user.id,
    )

    ingest_document(
        db, org.id,
        title="AI Systems Engineering Technical Rubric",
        pages=[{
            "page": 1,
            "text": (
                "CORE COMPETENCIES\n"
                "Candidates for Senior AI Systems Engineer roles are evaluated on production Python and FastAPI architecture, "
                "Retrieval-Augmented Generation (RAG) pipelines, hybrid vector and BM25 search, citation faithfulness, "
                "and LangGraph multi-agent workflow orchestration with checkpointing and human-in-the-loop approval gates.\n\n"
                "INFRASTRUCTURE & RELIABILITY\n"
                "Production experience with Docker, Kubernetes, PostgreSQL with pgvector, observability, automated evaluation "
                "suites, and prompt-injection defense is strongly valued. Look for quantified impact metrics, latency SLAs, "
                "and honest articulation of architectural trade-offs."
            ),
        }],
        doc_type="rubric", source_id=src_rubric.id, created_by=admin_user.id,
    )

    # Recruitment Projects
    proj_ai = Project(
        org_id=org.id, name="Q1 Agentic AI Platform Expansion", department="AI Platform",
        description="Building core multi-agent orchestration, RAG evaluation, and MCP integration infrastructure.",
        status="active", target_hires=3, hiring_manager="Dr. Maya Patel", created_by=admin_user.id,
    )
    proj_core = Project(
        org_id=org.id, name="Enterprise SaaS & Cloud Reliability", department="Platform Engineering",
        description="Scaling multi-tenant FastAPI backend, React frontend, and Kubernetes cloud deployments.",
        status="active", target_hires=2, hiring_manager="James Thornton", created_by=admin_user.id,
    )
    db.add_all([proj_ai, proj_core])
    db.flush()

    # Open Jobs
    jd_specs = [
        (
            proj_ai.id, "Senior AI Systems Engineer (LangGraph & RAG)", "Remote (Global)", "Senior",
            "Role Overview\nDesign and operate enterprise agentic AI workflows with strong grounding and human oversight.\n\n"
            "Requirements\n- 5+ years of production experience in Python and FastAPI\n"
            "- Hands-on experience building RAG pipelines, hybrid retrieval, and vector search\n"
            "- Experience with LangGraph, LangChain, OpenAI, or Anthropic LLM APIs\n"
            "- Strong database fundamentals in PostgreSQL and pgvector\n"
            "- Production deployment experience with Docker and Kubernetes\n\n"
            "Preferred\n- Experience with MCP (Model Context Protocol) tool servers\n"
            "- Automated LLM evaluation frameworks and prompt-injection defense\n\n"
            "Responsibilities\n- Architect multi-agent workflows with human approval gates\n"
            "- Improve retrieval precision, citation faithfulness, and cost efficiency",
        ),
        (
            proj_core.id, "Staff Full-Stack Engineer (React & TypeScript)", "Hybrid – London", "Staff",
            "Role Overview\nOwn our enterprise SaaS dashboard experience and REST API contracts.\n\n"
            "Requirements\n- 6+ years building web apps with React, TypeScript, and Next.js\n"
            "- Solid backend API experience with Node.js or Python FastAPI\n"
            "- Experience with SQL, Redis, and CI/CD via GitHub Actions\n\n"
            "Preferred\n- Experience with enterprise RBAC, SSO, and multi-tenant SaaS design\n"
            "- Familiarity with Playwright/Cypress testing and Tailwind CSS\n\n"
            "Responsibilities\n- Ship accessible, responsive recruiter workflows and data visualizations\n"
            "- Mentor engineers across frontend and API reliability",
        ),
        (
            proj_core.id, "Cloud Infrastructure & Security Architect", "Hybrid – New York", "Principal",
            "Role Overview\nLead multi-tenant Kubernetes reliability, IAM, and SOC 2 compliance.\n\n"
            "Requirements\n- 7+ years with AWS or GCP, Kubernetes, Terraform, and Docker\n"
            "- Deep knowledge of OAuth2, JWT, RBAC, SOC 2, and GDPR controls\n"
            "- Observability experience with Prometheus, Grafana, and OpenTelemetry\n\n"
            "Preferred\n- PostgreSQL HA and pgvector scaling\n\n"
            "Responsibilities\n- Automate secure CI/CD deployments and tenant data isolation",
        ),
    ]
    jobs = []
    for pid, title, loc, sen, desc in jd_specs:
        parsed = deterministic_parse_job(desc, title)
        j = Job(
            org_id=org.id, project_id=pid, title=title, location=loc, seniority=sen, status="open",
            raw_description=desc, required_skills=parsed["required_skills"], preferred_skills=parsed["preferred_skills"],
            min_years_experience=parsed["min_years_experience"], technical_requirements=parsed["technical_requirements"],
            responsibilities=parsed["responsibilities"], analysis_json=parsed, analysis_status="completed",
        )
        db.add(j)
        db.flush()
        jobs.append(j)
        ingest_document(db, org.id, title=f"JD: {title}", pages=[{"page": 1, "text": desc}], doc_type="job_description", project_id=pid, created_by=admin_user.id)

    # Synthetic Candidates & Resumes
    synth_resumes = [
        (
            proj_ai.id, "Elena_Vance_Resume.txt", "screened",
            "Elena Vance\nSenior AI Platform Engineer | Remote, Berlin\nelena.vance@synthetic.example | +49 30 5550192\n\n"
            "SUMMARY\n7 years of experience building reliable enterprise AI platforms, APIs, and retrieval systems.\n\n"
            "EXPERIENCE\n"
            "Staff AI Engineer | Meridian Data Systems | 2022 - Present\n"
            "- Architected a multi-agent workflow engine using Python, FastAPI, LangGraph, and OpenAI / Anthropic APIs.\n"
            "- Built hybrid RAG search combining BM25 keyword retrieval and PostgreSQL pgvector embeddings, improving retrieval recall by 31%.\n"
            "- Deployed containerized microservices on Docker and Kubernetes with automated GitHub Actions CI/CD.\n"
            "- Implemented Model Context Protocol (MCP) tool server exposing 12 internal enterprise tools with RBAC.\n\n"
            "Senior Backend Engineer | Northstar Analytics | 2019 - 2022\n"
            "- Scaled SQLAlchemy and FastAPI services handling 18M daily requests at 99.95% uptime.\n"
            "- Led Redis caching migration reducing p95 API latency by 42%.\n\n"
            "PROJECTS\n- Open-source RAG evaluation harness measuring citation correctness and faithfulness.\n\n"
            "EDUCATION\nM.Sc. Computer Science — Technical University of Munich (2019)\n\n"
            "CERTIFICATIONS\n- AWS Certified Solutions Architect – Associate",
        ),
        (
            proj_ai.id, "Marcus_Chen_Resume.txt", "screened",
            "Marcus Chen\nLead Full-Stack Engineer | London, UK\nmarcus.chen@synthetic.example | +44 20 79460821\n\n"
            "SUMMARY\n8 years of experience delivering high-scale SaaS dashboards with React, TypeScript, and Python.\n\n"
            "EXPERIENCE\n"
            "Lead Full-Stack Engineer | FinPulse Cloud | 2021 - Present\n"
            "- Led frontend architecture in React, TypeScript, Next.js, and Tailwind CSS for 45,000 enterprise users.\n"
            "- Built GraphQL and FastAPI microservices backed by PostgreSQL and Redis.\n"
            "- Implemented SSO, OAuth2, JWT, and multi-tenant RBAC across 120 customer organisations.\n"
            "- Maintained CI/CD pipelines using GitHub Actions and Docker.\n\n"
            "Software Engineer | BrightScale | 2018 - 2021\n"
            "- Delivered real-time Node.js notification services and automated testing suites.\n\n"
            "EDUCATION\nB.Eng. Software Engineering — Imperial College London (2018)",
        ),
        (
            proj_ai.id, "Aarav_Nair_Resume.txt", "new",
            "Aarav Nair\nMachine Learning Engineer | Bengaluru, India\naarav.nair@synthetic.example | +91 80 55501472\n\n"
            "SUMMARY\n4 years of experience in NLP, embeddings, Python APIs, and applied LLM evaluation.\n\n"
            "EXPERIENCE\n"
            "ML Engineer | VectorForge AI | 2023 - Present\n"
            "- Developed RAG document chunking and semantic search pipelines in Python, LangChain, and OpenAI.\n"
            "- Built automated pytest evaluation benchmarks tracking precision, recall, and faithfulness.\n"
            "- Packaged inference endpoints with FastAPI and Docker on AWS.\n\n"
            "Data Scientist | Kinetix Labs | 2022 - 2023\n"
            "- Trained PyTorch and Scikit-learn classification models on structured customer datasets.\n\n"
            "EDUCATION\nB.Tech. Data Science — IIIT Bangalore (2022)",
        ),
        (
            proj_core.id, "Hannah_Lindqvist_Resume.txt", "interview",
            "Hannah Lindqvist\nPrincipal Cloud Security Engineer | New York, USA\nhannah.lindqvist@synthetic.example | +1 212 5550184\n\n"
            "SUMMARY\n9 years of experience securing multi-tenant Kubernetes platforms on AWS and GCP.\n\n"
            "EXPERIENCE\n"
            "Principal SRE & Security Architect | CloudVault | 2021 - Present\n"
            "- Designed Terraform-managed multi-region Kubernetes clusters serving regulated fintech customers.\n"
            "- Led SOC 2 Type II and GDPR compliance programs with RBAC, JWT, OAuth2, and audit logging.\n"
            "- Deployed Prometheus, Grafana, and OpenTelemetry reducing incident MTTR by 48%.\n\n"
            "DevOps Engineer | HarborTech | 2017 - 2021\n"
            "- Automated Docker builds and zero-downtime CI/CD releases via GitHub Actions.\n\n"
            "EDUCATION\nM.Sc. Distributed Systems — KTH Royal Institute of Technology (2017)\n\n"
            "CERTIFICATIONS\n- Certified Kubernetes Security Specialist (CKS)",
        ),
    ]

    candidates = []
    for pid, fname, stage, text in synth_resumes:
        parsed = deterministic_parse_resume(text, fname)
        c = Candidate(
            org_id=org.id, project_id=pid, full_name=parsed["full_name"], email=parsed["email"],
            phone=parsed["phone"], location=parsed["location"], current_title=parsed["current_title"],
            years_experience=parsed["years_experience"], pipeline_stage=stage, summary=parsed["summary"],
            skills=parsed["skills"], education=parsed["education"], employment_history=parsed["employment_history"],
            certifications=parsed["certifications"], projects_list=parsed["projects"],
            achievements=parsed["achievements"], uncertainties=parsed["uncertainties"], source="synthetic_demo",
        )
        db.add(c)
        db.flush()
        candidates.append(c)
        r = Resume(
            org_id=org.id, candidate_id=c.id, filename=fname, file_type="txt", file_size_bytes=len(text.encode()),
            content_hash=f"demo-{c.id[:12]}", version=1, page_count=1, raw_text=text,
            page_texts=[{"page": 1, "text": text}], extracted_data=parsed,
            extraction_flags=parsed["uncertainties"], processing_status="completed", uploaded_by=admin_user.id,
        )
        db.add(r)
        ingest_document(
            db, org.id, title=f"Resume: {c.full_name} (v1)", filename=fname,
            pages=[{"page": 1, "text": text}], doc_type="resume", project_id=pid,
            candidate_id=c.id, metadata_json={"synthetic": True}, created_by=admin_user.id,
        )

    # Default External Integration (Mock ATS)
    db.add(ExternalIntegration(
        org_id=org.id, name="Acme Sandbox ATS Connector", provider="mock_ats", status="connected",
        config_json={"mode": "sandbox_mock", "bi_directional": True, "requires_approval_on_export": True},
    ))
    db.add(ExternalIntegration(
        org_id=org.id, name="Microsoft Graph (Mail & Calendar)", provider="microsoft_graph", status="not_configured",
        config_json={"mode": "extension_ready", "scopes": ["Mail.ReadWrite", "Calendars.ReadWrite"]},
    ))
    db.commit()

    # Run 1 real LangGraph workflow for Elena Vance against Senior AI Systems Engineer (paused at Human Approval)
    execute_recruitment_workflow(
        db=db, org_id=org.id, job_id=jobs[0].id, candidate_id=candidates[0].id,
        project_id=proj_ai.id, user_id=admin_user.id, include_outreach=True, require_approval=True,
    )

    # Run 1 completed baseline evaluation on synthetic dataset
    ds = ensure_default_dataset(db, org.id)
    run_evaluation(db, org.id, ds, run_label="Initial Synthetic Baseline", model_name="local_hybrid_rag_v1", prompt_version="v1.0")

    record_audit_log(db, org.id, "system.seed", "organisation", org.id, user_id=admin_user.id, details={"note": "Seeded synthetic demo workspace for Acme AI Labs"})
