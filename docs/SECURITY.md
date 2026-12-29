# TalentIQ Security Architecture

- **Password Security**: `bcrypt` with per-user salt (12 rounds).
- **Session Security**: Signed HS256 JWT tokens with expiration, `jti`, `sub`, `org_id`, and `role`.
- **RBAC Enforcement**: Backend dependency checks (`require_permission`) across 4 roles (`org_admin`, `recruitment_manager`, `recruiter`, `reviewer`). Frontend checks are purely cosmetic UX.
- **Tenant Isolation**: Every ORM query filters explicitly by authenticated `ctx.org_id`. Cross-tenant MCP tool calls raise `PermissionError`.
- **Prompt-Injection Defense**: Uploaded resumes and KB documents are scanned and sanitized (`sanitize_untrusted_text`) before indexing or prompt insertion; flagged attempts are stored and surfaced in the UI.
- **Secret Redaction**: `redact_secrets()` strips API keys, bearer tokens, and passwords from audit logs and LLM error logs.
- **File Validation**: Extension allow-list (`.pdf`, `.docx`, `.txt`, `.md`), empty-file rejection, max size cap (`MAX_UPLOAD_SIZE_MB`), and SHA-256 content hashing for duplicate detection.
- **Responsible AI Safeguards**: No autonomous rejections, no inference of protected characteristics, explicit documentary citations, and backend-enforced approval gates prior to outreach or external sync.
- **HTTP Security Headers**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`.
- **Data Retention & Deletion**: Organisation-level retention policy (`data_retention_days`) plus admin `DELETE /api/candidates/{id}` endpoint.
