"""Offline deterministic local embedding service with replaceable provider interface.

Produces normalized dense vectors using multi-scale token + character n-gram
random projections (deterministic SHA-256 feature hashing) so semantic and
near-lexical similarity work 100% offline with zero downloads or API keys.

To swap to OpenAI / sentence-transformers / Voyage later, implement BaseEmbeddingProvider
and select it via EMBEDDING_PROVIDER in .env.
"""
from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod
from typing import List

import numpy as np

from app.core.config import settings

# Curated recruitment domain concept clusters for semantic bridging offline
_CONCEPT_CLUSTERS = {
    "python_eco": {"python", "fastapi", "django", "flask", "pytest", "pydantic", "sqlalchemy", "asyncio"},
    "js_ts_eco": {"javascript", "typescript", "react", "nextjs", "vue", "node", "nodejs", "frontend", "tailwind"},
    "cloud_devops": {"aws", "gcp", "azure", "kubernetes", "k8s", "docker", "terraform", "helm", "ci", "cd", "devops", "sre"},
    "data_ml": {"machine", "learning", "ml", "ai", "llm", "nlp", "rag", "pytorch", "tensorflow", "langchain", "langgraph", "embeddings", "vector"},
    "databases": {"postgresql", "postgres", "pgvector", "sql", "mysql", "mongodb", "redis", "elasticsearch", "sqlite", "bigquery", "snowflake"},
    "architecture": {"microservices", "distributed", "api", "rest", "graphql", "kafka", "grpc", "scalability", "latency", "observability"},
    "security": {"oauth", "jwt", "rbac", "soc2", "gdpr", "encryption", "iam", "security", "audit", "compliance", "sso"},
    "leadership": {"lead", "senior", "staff", "principal", "architect", "mentor", "mentoring", "manager", "ownership", "stakeholder"},
    "mcp_agents": {"mcp", "agent", "agentic", "workflow", "orchestration", "tool", "calling", "automation"},
}

_WORD_TO_CLUSTER = {}
for _cid, _words in _CONCEPT_CLUSTERS.items():
    for _w in _words:
        _WORD_TO_CLUSTER.setdefault(_w, []).append(_cid)

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "you", "your", "our", "their", "they",
    "will", "can", "all", "into", "over", "more", "than", "also", "been", "being",
    "about", "which", "when", "what", "where", "while", "using", "used", "work",
    "worked", "including", "across", "within", "such", "other", "both", "each",
}


def tokenize(text: str) -> List[str]:
    tokens = re.findall(r"[a-zA-Z0-9+#./_-]{2,}", (text or "").lower())
    return [t.strip("._-") for t in tokens if len(t) >= 2 and t not in _STOPWORDS]


class BaseEmbeddingProvider(ABC):
    provider_name: str
    model_name: str
    dimension: int

    @abstractmethod
    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        raise NotImplementedError

    def embed_query(self, text: str) -> List[float]:
        return self.embed_texts([text])[0]


class LocalHashedSemanticEmbeddingProvider(BaseEmbeddingProvider):
    """Deterministic offline embedding model combining word, bigram, char-trigram, and concept hashing."""

    def __init__(self, dimension: int = 256) -> None:
        self.provider_name = "local_hashed_semantic"
        self.model_name = f"talentiq-local-semantic-v1-{dimension}d"
        self.dimension = dimension

    def _add_feature(self, vec: np.ndarray, feature: str, weight: float) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        h1 = int.from_bytes(digest[:4], "little")
        h2 = int.from_bytes(digest[4:], "little")
        idx = h1 % self.dimension
        sign = 1.0 if (h2 & 1) == 0 else -1.0
        vec[idx] += sign * weight

    def _embed_single(self, text: str) -> List[float]:
        vec = np.zeros(self.dimension, dtype=np.float32)
        tokens = tokenize(text)
        if not tokens:
            return vec.tolist()

        # Sublinear TF weighting
        counts = {}
        for tok in tokens:
            counts[tok] = counts.get(tok, 0) + 1

        for tok, cnt in counts.items():
            tf = 1.0 + math.log(cnt)
            self._add_feature(vec, f"w:{tok}", tf * 1.4)
            # Character n-grams for morphological/fuzzy matching
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    self._add_feature(vec, f"c3:{tok[i:i+3]}", tf * 0.22)
            # Concept cluster bridging (gives semantic recall offline)
            for cluster in _WORD_TO_CLUSTER.get(tok, []):
                self._add_feature(vec, f"sem:{cluster}", tf * 1.05)

        # Word bigrams for phrase fidelity
        for i in range(len(tokens) - 1):
            self._add_feature(vec, f"bg:{tokens[i]}_{tokens[i+1]}", 0.9)

        norm = float(np.linalg.norm(vec))
        if norm > 1e-8:
            vec /= norm
        return [round(float(x), 6) for x in vec]

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        return [self._embed_single(t) for t in texts]


def get_embedding_provider() -> BaseEmbeddingProvider:
    return LocalHashedSemanticEmbeddingProvider(dimension=settings.EMBEDDING_DIMENSION)


def cosine_similarity(v1: List[float], v2: List[float]) -> float:
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0
    a = np.asarray(v1, dtype=np.float32)
    b = np.asarray(v2, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom < 1e-8:
        return 0.0
    return float(np.dot(a, b) / denom)
