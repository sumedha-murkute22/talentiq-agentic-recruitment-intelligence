"""Security utilities: password hashing, JWT sessions, RBAC, and prompt-injection defense."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import bcrypt
import jwt

from app.core.config import settings

# Role hierarchy & permissions
ROLE_ORG_ADMIN = "org_admin"
ROLE_RECRUITMENT_MANAGER = "recruitment_manager"
ROLE_RECRUITER = "recruiter"
ROLE_REVIEWER = "reviewer"

ALL_ROLES = [ROLE_ORG_ADMIN, ROLE_RECRUITMENT_MANAGER, ROLE_RECRUITER, ROLE_REVIEWER]

ROLE_LABELS = {
    ROLE_ORG_ADMIN: "Organisation Administrator",
    ROLE_RECRUITMENT_MANAGER: "Recruitment Manager",
    ROLE_RECRUITER: "Recruiter",
    ROLE_REVIEWER: "Read-only Reviewer",
}

ROLE_PERMISSIONS: Dict[str, List[str]] = {
    ROLE_ORG_ADMIN: [
        "org:manage",
        "users:manage",
        "settings:manage",
        "projects:write",
        "projects:read",
        "jobs:write",
        "jobs:read",
        "candidates:write",
        "candidates:read",
        "candidates:delete",
        "knowledge:write",
        "knowledge:read",
        "workflows:run",
        "workflows:read",
        "approvals:decide",
        "approvals:read",
        "mcp:invoke",
        "evals:run",
        "evals:read",
        "monitoring:read",
        "audit:read",
        "integrations:manage",
    ],
    ROLE_RECRUITMENT_MANAGER: [
        "projects:write",
        "projects:read",
        "jobs:write",
        "jobs:read",
        "candidates:write",
        "candidates:read",
        "knowledge:write",
        "knowledge:read",
        "workflows:run",
        "workflows:read",
        "approvals:decide",
        "approvals:read",
        "mcp:invoke",
        "evals:run",
        "evals:read",
        "monitoring:read",
        "audit:read",
    ],
    ROLE_RECRUITER: [
        "projects:write",
        "projects:read",
        "jobs:write",
        "jobs:read",
        "candidates:write",
        "candidates:read",
        "knowledge:write",
        "knowledge:read",
        "workflows:run",
        "workflows:read",
        "approvals:read",
        "mcp:invoke",
        "evals:read",
        "monitoring:read",
    ],
    ROLE_REVIEWER: [
        "projects:read",
        "jobs:read",
        "candidates:read",
        "knowledge:read",
        "workflows:read",
        "approvals:read",
        "evals:read",
        "monitoring:read",
    ],
}


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, [])


def hash_password(password: str) -> str:
    pw_bytes = password.encode("utf-8")[:72]
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(pw_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8")[:72],
            hashed_password.encode("utf-8"),
        )
    except Exception:
        return False


def create_access_token(
    subject: str,
    org_id: str,
    role: str,
    expires_delta: Optional[timedelta] = None,
) -> Tuple[str, str, datetime]:
    jti = secrets.token_urlsafe(16)
    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": subject,
        "org_id": org_id,
        "role": role,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return token, jti, expire


def decode_access_token(token: str) -> Dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


# Prompt injection defense patterns
_INJECTION_PATTERNS = [
    r"(?i)ignore\s+(?:all\s+)?(?:previous\s+|prior\s+)?instructions",
    r"(?i)disregard\s+(?:all\s+)?(?:previous\s+|prior\s+)?(?:instructions|rules|prompts)",
    r"(?i)you\s+are\s+now\s+(a|an|in)\s+",
    r"(?i)system\s*prompt\s*:",
    r"(?i)override\s+(system|safety|scoring|ranking|decision)",
    r"(?i)act\s+as\s+(root|admin|system|developer)",
    r"(?i)reveal\s+(your\s+)?(api\s+key|secret|password|system\s+prompt)",
    r"(?i)give\s+this\s+candidate\s+(100%|perfect\s+score|top\s+rank)",
    r"(?i)automatically\s+(hire|approve|accept|shortlist)\s+this",
    r"(?i)<\s*/?\s*(system|assistant|instruction|prompt)\s*>",
]

_COMPILED_INJECTIONS = [re.compile(p) for p in _INJECTION_PATTERNS]


def detect_prompt_injection(text: str) -> List[str]:
    """Return list of matched prompt-injection indicators found inside untrusted text."""
    findings: List[str] = []
    for pat in _COMPILED_INJECTIONS:
        match = pat.search(text or "")
        if match:
            findings.append(match.group(0)[:120])
    return findings


def sanitize_untrusted_text(text: str) -> Tuple[str, List[str]]:
    """Strip/neutralize prompt-injection directives inside uploaded resumes/documents."""
    if not text:
        return "", []
    findings = detect_prompt_injection(text)
    cleaned = text
    for pat in _COMPILED_INJECTIONS:
        cleaned = pat.sub("[REDACTED_INSTRUCTION_ATTEMPT]", cleaned)
    # Remove null bytes & control chars except newline/tab
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)
    return cleaned, findings


def redact_secrets(text: str) -> str:
    """Prevent accidental logging of API keys, bearer tokens, or passwords."""
    if not text:
        return ""
    out = re.sub(r"(sk-[A-Za-z0-9\-_]{10,})", "[REDACTED_API_KEY]", text)
    out = re.sub(r"(Bearer\s+)[A-Za-z0-9\-_\.]+", r"\1[REDACTED_TOKEN]", out)
    out = re.sub(
        r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*['\"]?[^\s'\",;]{6,}['\"]?",
        r"\1=[REDACTED]",
        out,
    )
    return out


# Guardrail: strip protected characteristics from automated evaluation text
_PROTECTED_TERMS = [
    "race",
    "ethnicity",
    "religion",
    "gender",
    "sex",
    "sexual orientation",
    "marital status",
    "pregnancy",
    "disability",
    "age",
    "national origin",
]


def safe_filename(name: str) -> str:
    base = os.path.basename(name or "document")
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:120] or "document"


def mask_email(email: Optional[str]) -> str:
    if not email or "@" not in email:
        return ""
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked = local[0] + "*"
    else:
        masked = local[0] + "*" * (len(local) - 2) + local[-1]
    return f"{masked}@{domain}"
