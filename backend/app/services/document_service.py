"""Document & Resume processing pipeline.

Supports PDF, DOCX, and TXT/MD files with:
- File type & size validation
- SHA-256 duplicate detection & versioning
- Page-level text extraction
- Prompt-injection detection & sanitization
- Structured candidate attribute extraction (never inventing unsupported details)
- Uncertainty & missing-field flagging
"""
from __future__ import annotations

import io
import re
from typing import Any, Dict, List, Tuple

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.core.security import sanitize_untrusted_text

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}

SKILL_TAXONOMY = [
    "Python", "FastAPI", "Django", "Flask", "SQLAlchemy", "Pydantic", "Pytest",
    "TypeScript", "JavaScript", "React", "Next.js", "Node.js", "Vue.js", "Tailwind CSS",
    "HTML", "CSS", "SQL", "PostgreSQL", "pgvector", "MySQL", "SQLite", "MongoDB", "Redis",
    "Elasticsearch", "Kafka", "RabbitMQ", "gRPC", "GraphQL", "REST API", "Microservices",
    "Docker", "Kubernetes", "Terraform", "Helm", "AWS", "GCP", "Azure", "CI/CD",
    "GitHub Actions", "Linux", "Prometheus", "Grafana", "OpenTelemetry",
    "LangChain", "LangGraph", "MCP", "Model Context Protocol", "OpenAI", "Anthropic",
    "RAG", "Embeddings", "Vector Search", "BM25", "NLP", "Machine Learning", "PyTorch",
    "TensorFlow", "Scikit-learn", "Pandas", "NumPy", "Spark", "Airflow", "dbt",
    "Snowflake", "BigQuery", "Java", "Spring Boot", "Go", "Rust", "C++", "C#", ".NET",
    "OAuth2", "JWT", "RBAC", "SSO", "SOC 2", "GDPR", "Security", "System Design",
    "Agile", "Product Management", "Stakeholder Management", "Mentoring",
]


def validate_upload_file(filename: str, size_bytes: int, max_mb: int = 15) -> str:
    lower = (filename or "").lower()
    ext = ""
    for allowed in ALLOWED_EXTENSIONS:
        if lower.endswith(allowed):
            ext = allowed
            break
    if not ext:
        raise ValueError(
            f"Unsupported file format for '{filename}'. Allowed formats: PDF, DOCX, TXT, MD."
        )
    max_bytes = max_mb * 1024 * 1024
    if size_bytes <= 0:
        raise ValueError("Uploaded file is empty.")
    if size_bytes > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {max_mb} MB.")
    return ext.lstrip(".")


def extract_pages_from_bytes(content: bytes, file_type: str) -> List[Dict[str, Any]]:
    """Extract page-indexed text from PDF, DOCX, or TXT/MD bytes."""
    pages: List[Dict[str, Any]] = []
    if file_type == "pdf":
        reader = PdfReader(io.BytesIO(content))
        for i, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append({"page": i, "text": text})
        if not pages:
            pages.append({"page": 1, "text": ""})
    elif file_type == "docx":
        doc = DocxDocument(io.BytesIO(content))
        paras = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    paras.append(row_text)
        # Chunk paragraphs into pseudo-pages (~3000 chars each) to preserve section ordering
        buf: List[str] = []
        buf_len = 0
        page_num = 1
        for p in paras:
            buf.append(p)
            buf_len += len(p)
            if buf_len >= 2800:
                pages.append({"page": page_num, "text": "\n".join(buf)})
                buf, buf_len = [], 0
                page_num += 1
        if buf or not pages:
            pages.append({"page": page_num, "text": "\n".join(buf)})
    else:
        raw = content.decode("utf-8", errors="replace")
        # Split on form-feed or explicit page markers if present
        if "\f" in raw:
            parts = raw.split("\f")
            for idx, part in enumerate(parts, start=1):
                if part.strip():
                    pages.append({"page": idx, "text": part.strip()})
        else:
            pages.append({"page": 1, "text": raw.strip()})

    return pages


def clean_and_sanitize_pages(pages: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], str, List[str]]:
    all_warnings: List[str] = []
    cleaned_pages: List[Dict[str, Any]] = []
    for p in pages:
        sanitized, warnings = sanitize_untrusted_text(p.get("text", ""))
        sanitized = re.sub(r"[ \t]+", " ", sanitized)
        sanitized = re.sub(r"\n{3,}", "\n\n", sanitized).strip()
        cleaned_pages.append({"page": p["page"], "text": sanitized})
        all_warnings.extend(warnings)
    full_text = "\n\n".join(f"[Page {p['page']}]\n{p['text']}" for p in cleaned_pages if p["text"])
    return cleaned_pages, full_text, list(dict.fromkeys(all_warnings))


def extract_skills_from_text(text: str) -> List[str]:
    lower = f" {(text or '').lower()} "
    # Split into clauses to skip negated mentions like "no kubernetes mentioned" or "without docker"
    found: List[str] = []
    for skill in SKILL_TAXONOMY:
        s_low = skill.lower()
        if s_low in ("c++", "c#", ".net"):
            if s_low in lower:
                found.append(skill)
            continue
        pattern = re.compile(rf"(?<![a-z0-9]){re.escape(s_low)}(?![a-z0-9])")
        for m in pattern.finditer(lower):
            prefix = lower[max(0, m.start() - 28) : m.start()]
            if re.search(r"\b(no|not|without|lacks|missing|none)\s+(?:\w+\s+){0,2}$", prefix):
                continue
            found.append(skill)
            break
    return found


def deterministic_parse_resume(text: str, filename: str = "") -> Dict[str, Any]:
    """Evidence-faithful rule-based resume extractor used standalone or to validate LLM output."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip() and not ln.strip().startswith("[Page ")]
    uncertainties: List[str] = []

    # Email
    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text or "")
    email = email_match.group(0) if email_match else ""
    if not email:
        uncertainties.append("Email address not found in document.")

    # Phone
    phone_match = re.search(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}", text or "")
    phone = phone_match.group(0).strip() if phone_match else ""

    # Name heuristic (first short alphabetic line without email/phone)
    full_name = ""
    for ln in lines[:6]:
        if "@" in ln or re.search(r"\d{4}", ln) or len(ln) > 60:
            continue
        if re.match(r"^(resume|curriculum vitae|cv|summary|profile)\b", ln, re.I):
            continue
        if re.match(r"^[A-Za-z][A-Za-z .'-]{2,48}$", ln):
            full_name = ln
            break
    if not full_name:
        stem = re.sub(r"\.(pdf|docx|txt|md)$", "", filename or "", flags=re.I)
        stem = re.sub(r"[_-]+", " ", stem).strip()
        full_name = stem.title() if stem else "Unknown Candidate"
        uncertainties.append("Candidate name inferred from filename; please verify.")

    # Current title heuristic
    current_title = ""
    for ln in lines[1:8]:
        if any(kw in ln.lower() for kw in ("engineer", "developer", "architect", "scientist", "manager", "lead", "analyst", "designer", "director", "specialist")):
            if len(ln) <= 90 and "@" not in ln:
                current_title = ln.split("|")[0].strip()
                break

    # Location heuristic
    location = ""
    loc_match = re.search(r"(?:Location|Based in|Address)\s*:\s*([^\n|]{2,60})", text or "", re.I)
    if loc_match:
        location = loc_match.group(1).strip()
    else:
        for ln in lines[:5]:
            if re.search(r"\b(Remote|Hybrid|San Francisco|New York|London|Berlin|Bengaluru|Bangalore|Toronto|Austin|Seattle|Dublin|Singapore|Mumbai|Hyderabad)\b", ln, re.I):
                parts = [p.strip() for p in re.split(r"[|•·]", ln) if re.search(r"(Remote|Hybrid|[A-Z][a-z]+)", p)]
                if parts:
                    location = parts[-1][:60]
                    break

    # Years of experience
    years_exp = 0.0
    exp_match = re.search(r"(\d+(?:\.\d+)?)\+?\s*years?\s+(?:of\s+)?(?:experience|building|developing|leading)", text or "", re.I)
    if exp_match:
        years_exp = float(exp_match.group(1))
    else:
        # Derive rough span from 4-digit years in employment lines
        yr_vals = [int(y) for y in re.findall(r"\b(20\d{2}|199\d)\b", text or "")]
        if len(yr_vals) >= 2:
            span = max(yr_vals) - min(yr_vals)
            if 0 < span <= 35:
                years_exp = float(span)
                uncertainties.append("Years of experience estimated from date range in resume.")
    if years_exp == 0.0:
        uncertainties.append("Total years of experience not explicitly stated.")

    skills = extract_skills_from_text(text)
    if not skills:
        uncertainties.append("No recognized technical skills detected automatically.")

    # Section-aware extraction
    sections: Dict[str, List[str]] = {"summary": [], "experience": [], "education": [], "certifications": [], "projects": [], "achievements": []}
    current_sec = "summary"
    for ln in lines:
        low = ln.lower().strip(":")
        if len(ln) < 42:
            if any(k in low for k in ("experience", "employment", "work history", "career")):
                current_sec = "experience"
                continue
            if any(k in low for k in ("education", "academic")):
                current_sec = "education"
                continue
            if any(k in low for k in ("certification", "certificates", "licenses")):
                current_sec = "certifications"
                continue
            if any(k in low for k in ("projects", "key projects", "selected work")):
                current_sec = "projects"
                continue
            if any(k in low for k in ("achievement", "awards", "honors", "publications")):
                current_sec = "achievements"
                continue
            if any(k in low for k in ("skills", "technical stack", "technologies", "core competencies")):
                current_sec = "skills"
                continue
        if current_sec in sections:
            sections[current_sec].append(ln)

    summary_text = " ".join(sections["summary"][:4])[:600]
    if not summary_text and len(lines) > 2:
        summary_text = " ".join(lines[2:5])[:450]

    employment_history = []
    for ln in sections["experience"][:12]:
        if re.search(r"\b(20\d{2}|199\d|present|current)\b", ln, re.I) or "|" in ln or " - " in ln:
            employment_history.append({"role_line": ln[:220]})
    if not employment_history and sections["experience"]:
        employment_history = [{"role_line": ln[:220]} for ln in sections["experience"][:5]]
    if not employment_history:
        uncertainties.append("Structured employment history could not be clearly parsed.")

    education = [{"entry": ln[:200]} for ln in sections["education"][:6]]
    if not education:
        uncertainties.append("Education section not found or not clearly labeled.")

    certifications = [ln.lstrip("-•* ").strip()[:160] for ln in sections["certifications"][:8] if len(ln) > 3]
    projects = [{"description": ln.lstrip("-•* ").strip()[:240]} for ln in sections["projects"][:8] if len(ln) > 6]
    achievements = [ln.lstrip("-•* ").strip()[:240] for ln in sections["achievements"][:8] if len(ln) > 6]
    if not achievements:
        # Collect quantified bullets from experience
        for ln in sections["experience"]:
            if re.search(r"\b\d+%|\$\d|\d+x\b|\d+\s*(ms|users|requests|engineers)", ln, re.I):
                achievements.append(ln.lstrip("-•* ").strip()[:220])
                if len(achievements) >= 5:
                    break

    return {
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "location": location,
        "current_title": current_title,
        "years_experience": years_exp,
        "summary": summary_text,
        "skills": skills,
        "education": education,
        "employment_history": employment_history,
        "certifications": certifications,
        "projects": projects,
        "achievements": achievements,
        "uncertainties": uncertainties,
    }


def deterministic_parse_job(raw_description: str, title: str = "") -> Dict[str, Any]:
    """Extract required skills, preferred skills, experience, and responsibilities from a JD."""
    text = raw_description or ""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    req_lines: List[str] = []
    pref_lines: List[str] = []
    resp_lines: List[str] = []
    section = "general"

    for ln in lines:
        low = ln.lower()
        if len(ln) < 60:
            if any(k in low for k in ("preferred", "nice to have", "bonus", "plus")):
                section = "preferred"
                continue
            if any(k in low for k in ("requirement", "must have", "qualification", "what you bring", "required")):
                section = "required"
                continue
            if any(k in low for k in ("responsibilit", "what you will do", "what you'll do", "role overview", "duties")):
                section = "responsibilities"
                continue
        if section == "preferred":
            pref_lines.append(ln.lstrip("-•* "))
        elif section == "required":
            req_lines.append(ln.lstrip("-•* "))
        elif section == "responsibilities":
            resp_lines.append(ln.lstrip("-•* "))

    req_skills = extract_skills_from_text(" ".join(req_lines)) if req_lines else []
    pref_skills = extract_skills_from_text(" ".join(pref_lines)) if pref_lines else []
    all_skills = extract_skills_from_text(text)

    if not req_skills:
        # Put non-preferred skills into required
        req_skills = [s for s in all_skills if s not in pref_skills]
    else:
        for s in all_skills:
            if s not in req_skills and s not in pref_skills:
                pref_skills.append(s)

    exp_match = re.search(r"(\d+(?:\.\d+)?)\+?\s*years?", text, re.I)
    min_years = float(exp_match.group(1)) if exp_match else 0.0

    tech_reqs = [ln[:200] for ln in req_lines[:8]] or [f"Demonstrated proficiency in {s}" for s in req_skills[:6]]
    resps = [ln[:200] for ln in resp_lines[:8]]

    summary = (
        f"{title or 'Role'} requiring {min_years:g}+ years of experience "
        f"with core skills in {', '.join(req_skills[:6]) or 'relevant domain areas'}."
    )
    return {
        "required_skills": req_skills,
        "preferred_skills": pref_skills,
        "min_years_experience": min_years,
        "technical_requirements": tech_reqs,
        "responsibilities": resps,
        "summary": summary,
    }
