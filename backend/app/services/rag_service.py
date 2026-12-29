"""RAG Knowledge Engine with hybrid retrieval (semantic + BM25-style keyword),
reranking, metadata/tenant filtering, source attribution, citation validation,
document versioning, and prompt-injection protection.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.security import compute_sha256, sanitize_untrusted_text
from app.db.models import Document, DocumentChunk, Embedding
from app.services.embedding_service import cosine_similarity, get_embedding_provider, tokenize


def chunk_pages(
    pages: List[Dict[str, Any]],
    chunk_size: int = 750,
    overlap: int = 120,
) -> List[Dict[str, Any]]:
    """Split page texts into overlapping chunks preserving page number and section headers."""
    chunks: List[Dict[str, Any]] = []
    idx = 0
    for p in pages:
        page_num = int(p.get("page", 1))
        text = (p.get("text") or "").strip()
        if not text:
            continue
        paragraphs = re.split(r"\n{2,}", text)
        buf = ""
        current_section = f"Page {page_num}"
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            first_line = para.splitlines()[0].strip()
            if len(first_line) <= 48 and first_line.isupper() or first_line.endswith(":"):
                current_section = first_line.rstrip(":")[:120]

            if len(buf) + len(para) + 2 <= chunk_size:
                buf = f"{buf}\n\n{para}".strip()
            else:
                if buf:
                    chunks.append({
                        "chunk_index": idx,
                        "page_number": page_num,
                        "section_title": current_section,
                        "content": buf,
                        "token_estimate": max(1, len(buf) // 4),
                    })
                    idx += 1
                # Handle very long paragraph
                if len(para) > chunk_size:
                    start = 0
                    while start < len(para):
                        slice_text = para[start : start + chunk_size]
                        chunks.append({
                            "chunk_index": idx,
                            "page_number": page_num,
                            "section_title": current_section,
                            "content": slice_text,
                            "token_estimate": max(1, len(slice_text) // 4),
                        })
                        idx += 1
                        start += max(1, chunk_size - overlap)
                    buf = ""
                else:
                    tail = buf[-overlap:] if overlap and buf else ""
                    buf = f"{tail}\n{para}".strip() if tail else para
        if buf:
            chunks.append({
                "chunk_index": idx,
                "page_number": page_num,
                "section_title": current_section,
                "content": buf,
                "token_estimate": max(1, len(buf) // 4),
            })
            idx += 1
    return chunks


def ingest_document(
    db: Session,
    org_id: str,
    title: str,
    pages: List[Dict[str, Any]],
    doc_type: str = "knowledge",
    filename: str = "",
    project_id: Optional[str] = None,
    source_id: Optional[str] = None,
    candidate_id: Optional[str] = None,
    metadata_json: Optional[Dict[str, Any]] = None,
    created_by: Optional[str] = None,
) -> Document:
    """Clean, sanitize, chunk, embed, and version a document inside the tenant's knowledge base."""
    sanitized_pages = []
    warnings: List[str] = []
    for p in pages:
        cleaned, found = sanitize_untrusted_text(p.get("text", ""))
        sanitized_pages.append({"page": p.get("page", 1), "text": cleaned})
        warnings.extend(found)

    full_text = "\n\n".join(p["text"] for p in sanitized_pages if p["text"])
    content_hash = compute_sha256(full_text.encode("utf-8"))

    # Versioning by org + title + doc_type + candidate_id
    prev_docs = (
        db.query(Document)
        .filter(
            Document.org_id == org_id,
            Document.title == title,
            Document.doc_type == doc_type,
            Document.candidate_id == candidate_id,
        )
        .order_by(Document.version.desc())
        .all()
    )
    next_version = (prev_docs[0].version + 1) if prev_docs else 1

    doc = Document(
        org_id=org_id,
        project_id=project_id,
        source_id=source_id,
        candidate_id=candidate_id,
        title=title,
        filename=filename or title,
        doc_type=doc_type,
        version=next_version,
        content_hash=content_hash,
        raw_content=full_text,
        metadata_json=metadata_json or {},
        injection_warnings=list(dict.fromkeys(warnings)),
        status="indexed",
        created_by=created_by,
    )
    db.add(doc)
    db.flush()

    chunks_data = chunk_pages(sanitized_pages)
    embedder = get_embedding_provider()
    vectors = embedder.embed_texts([c["content"] for c in chunks_data]) if chunks_data else []

    for cdata, vec in zip(chunks_data, vectors):
        chunk = DocumentChunk(
            org_id=org_id,
            project_id=project_id,
            document_id=doc.id,
            candidate_id=candidate_id,
            chunk_index=cdata["chunk_index"],
            page_number=cdata["page_number"],
            section_title=cdata["section_title"],
            content=cdata["content"],
            token_estimate=cdata["token_estimate"],
            metadata_json={
                "doc_title": title,
                "doc_type": doc_type,
                "doc_version": next_version,
                "candidate_id": candidate_id,
                **(metadata_json or {}),
            },
        )
        db.add(chunk)
        db.flush()

        emb = Embedding(
            org_id=org_id,
            chunk_id=chunk.id,
            provider=embedder.provider_name,
            model_name=embedder.model_name,
            dimension=embedder.dimension,
            vector_json=vec,
        )
        db.add(emb)

    doc.chunk_count = len(chunks_data)
    db.commit()
    db.refresh(doc)
    return doc


def _bm25_scores(query_tokens: List[str], docs_tokens: List[List[str]]) -> List[float]:
    n = len(docs_tokens)
    if n == 0 or not query_tokens:
        return [0.0] * n
    avg_dl = sum(len(d) for d in docs_tokens) / max(1, n)
    df: Dict[str, int] = {}
    for q in set(query_tokens):
        df[q] = sum(1 for d in docs_tokens if q in d)

    k1, b = 1.5, 0.75
    scores: List[float] = []
    for d in docs_tokens:
        dl = len(d)
        if dl == 0:
            scores.append(0.0)
            continue
        tf_map: Dict[str, int] = {}
        for tok in d:
            tf_map[tok] = tf_map.get(tok, 0) + 1
        score = 0.0
        for q in set(query_tokens):
            tf = tf_map.get(q, 0)
            if tf == 0:
                continue
            idf = math.log(1.0 + (n - df.get(q, 0) + 0.5) / (df.get(q, 0) + 0.5))
            denom = tf + k1 * (1.0 - b + b * dl / max(1.0, avg_dl))
            score += idf * (tf * (k1 + 1.0)) / denom
        scores.append(score)
    max_s = max(scores) if scores else 0.0
    if max_s > 1e-8:
        return [s / max_s for s in scores]
    return scores


def _rerank_score(query: str, content: str, base_score: float) -> float:
    """Lightweight cross-feature reranker rewarding exact phrase and multi-term coverage."""
    q_low = query.lower().strip()
    c_low = content.lower()
    boost = 0.0
    if len(q_low) >= 4 and q_low in c_low:
        boost += 0.25
    q_toks = set(tokenize(query))
    c_toks = set(tokenize(content))
    if q_toks:
        coverage = len(q_toks & c_toks) / len(q_toks)
        boost += 0.20 * coverage
    return round(min(1.0, base_score + boost), 4)


def retrieve_chunks(
    db: Session,
    org_id: str,
    query: str,
    top_k: int = 6,
    mode: str = "hybrid",
    project_id: Optional[str] = None,
    doc_type: Optional[str] = None,
    candidate_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Tenant-isolated hybrid (semantic + BM25 keyword) retrieval with reranking and source metadata."""
    q = (
        db.query(DocumentChunk, Document, Embedding)
        .join(Document, DocumentChunk.document_id == Document.id)
        .outerjoin(Embedding, Embedding.chunk_id == DocumentChunk.id)
        .filter(DocumentChunk.org_id == org_id, Document.org_id == org_id)
    )
    if project_id:
        q = q.filter((DocumentChunk.project_id == project_id) | (DocumentChunk.project_id.is_(None)))
    if doc_type:
        q = q.filter(Document.doc_type == doc_type)
    if candidate_id:
        q = q.filter(DocumentChunk.candidate_id == candidate_id)

    rows = q.all()
    if not rows:
        return []

    embedder = get_embedding_provider()
    q_vec = embedder.embed_query(query)
    q_tokens = tokenize(query)
    docs_tokens = [tokenize(chunk.content) for chunk, _, _ in rows]
    kw_scores = _bm25_scores(q_tokens, docs_tokens)

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for (chunk, doc, emb), kw_score in zip(rows, kw_scores):
        sem_score = cosine_similarity(q_vec, emb.vector_json) if emb and emb.vector_json else 0.0
        if mode == "semantic":
            base = max(0.0, sem_score)
        elif mode == "keyword":
            base = kw_score
        else:
            base = 0.52 * max(0.0, sem_score) + 0.48 * kw_score

        final_score = _rerank_score(query, chunk.content, base)
        if final_score <= 0.03 and mode != "hybrid":
            continue
        scored.append((
            final_score,
            {
                "chunk_id": chunk.id,
                "document_id": doc.id,
                "document_title": doc.title,
                "filename": doc.filename,
                "doc_type": doc.doc_type,
                "doc_version": doc.version,
                "candidate_id": chunk.candidate_id,
                "project_id": chunk.project_id,
                "page_number": chunk.page_number,
                "section_title": chunk.section_title,
                "content": chunk.content,
                "semantic_score": round(max(0.0, sem_score), 4),
                "keyword_score": round(kw_score, 4),
                "score": final_score,
                "citation_id": f"{doc.id[:8]}:p{chunk.page_number}:c{chunk.chunk_index}",
                "injection_warnings": doc.injection_warnings or [],
            },
        ))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def validate_citations(citations: List[Dict[str, Any]], retrieved: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], bool]:
    """Verify every citation maps back to an actual retrieved document chunk."""
    valid_ids = {r["citation_id"] for r in retrieved}
    valid_doc_ids = {r["document_id"] for r in retrieved}
    verified: List[Dict[str, Any]] = []
    all_valid = True
    for c in citations:
        cid = c.get("citation_id", "")
        did = c.get("document_id", "")
        is_ok = (cid in valid_ids) or (did in valid_doc_ids)
        if not is_ok:
            all_valid = False
        verified.append({**c, "verified": is_ok})
    return verified, all_valid
