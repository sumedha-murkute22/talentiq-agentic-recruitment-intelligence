"""Extensible external ATS / CRM integration adapters.

Provides:
- Working MockATSAdapter demonstrating bi-directional sync without commercial API keys
- MicrosoftGraphAdapter skeleton ready for tenant_id/client_id/client_secret configuration
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from app.core.config import settings


class BaseATSAdapter:
    provider: str

    def health_check(self) -> Dict[str, Any]:
        raise NotImplementedError

    def push_candidate(self, candidate: Dict[str, Any], job: Dict[str, Any] | None = None) -> Dict[str, Any]:
        raise NotImplementedError

    def fetch_open_requisitions(self) -> List[Dict[str, Any]]:
        raise NotImplementedError


class MockATSAdapter(BaseATSAdapter):
    """Functional local mock ATS adapter for demonstrations and automated tests."""

    provider = "mock_ats"

    def health_check(self) -> Dict[str, Any]:
        return {
            "provider": self.provider,
            "status": "connected",
            "mode": "sandbox_mock",
            "message": "Mock ATS adapter active for safe local demonstration.",
        }

    def push_candidate(self, candidate: Dict[str, Any], job: Dict[str, Any] | None = None) -> Dict[str, Any]:
        ext_id = f"ATS-CAND-{candidate.get('id', '0000')[:8].upper()}"
        return {
            "status": "synced",
            "provider": self.provider,
            "external_candidate_id": ext_id,
            "external_job_id": f"ATS-REQ-{job['id'][:6].upper()}" if job else None,
            "synced_at": datetime.now(timezone.utc).isoformat(),
            "payload_summary": {
                "name": candidate.get("full_name"),
                "stage": candidate.get("pipeline_stage"),
                "skills_count": len(candidate.get("skills") or []),
            },
        }

    def fetch_open_requisitions(self) -> List[Dict[str, Any]]:
        return [
            {
                "external_id": "ATS-REQ-1042",
                "title": "Senior Staff AI Systems Engineer",
                "department": "AI Platform",
                "location": "Remote (US/EU)",
                "status": "open",
            },
            {
                "external_id": "ATS-REQ-1089",
                "title": "Principal Backend Architect (Python)",
                "department": "Core Infrastructure",
                "location": "Hybrid – London",
                "status": "open",
            },
        ]


class MicrosoftGraphAdapter(BaseATSAdapter):
    """Extension adapter for Microsoft Graph (Mail drafts / Calendar interview invites)."""

    provider = "microsoft_graph"

    def is_configured(self) -> bool:
        return bool(
            settings.MS_GRAPH_TENANT_ID
            and settings.MS_GRAPH_CLIENT_ID
            and settings.MS_GRAPH_CLIENT_SECRET
        )

    def health_check(self) -> Dict[str, Any]:
        if not self.is_configured():
            return {
                "provider": self.provider,
                "status": "not_configured",
                "mode": "extension_ready",
                "message": "Set MS_GRAPH_TENANT_ID, MS_GRAPH_CLIENT_ID, and MS_GRAPH_CLIENT_SECRET to activate.",
            }
        return {
            "provider": self.provider,
            "status": "configured",
            "mode": "live",
            "message": "Microsoft Graph credentials present (untested without tenant consent).",
        }

    def push_candidate(self, candidate: Dict[str, Any], job: Dict[str, Any] | None = None) -> Dict[str, Any]:
        if not self.is_configured():
            raise RuntimeError("Microsoft Graph adapter is not configured.")
        return {
            "status": "queued",
            "provider": self.provider,
            "message": "Graph API outreach/calendar integration queued.",
        }

    def fetch_open_requisitions(self) -> List[Dict[str, Any]]:
        return []


def get_ats_adapter(provider: str = "mock_ats") -> BaseATSAdapter:
    if provider == "microsoft_graph":
        return MicrosoftGraphAdapter()
    return MockATSAdapter()
