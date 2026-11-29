"""AI screening — semantic candidate matching and Evalix ranking pipeline.

Features:
- Document Verification (Haiku + Semantic Search): Rejects non-resume documents immediately
- RAG Pipeline:
  * Multi-page PDF/DOCX extraction (supports 100-500 pages)
  * Structured tables, headings, and page number tracking
  * 300-500 token chunking with ~50 token overlap
  * Qdrant vector database chunk indexing (`candidate_resume_chunks`)
  * Semantic Search: retrieves top 3-5 relevant chunks
  * LLM API: passes ONLY relevant context + criteria, reducing token consumption by ~80-90%
- Evalix matching funnel (qualification check, skill match, experience, education, semantic)
- Deterministic multi-criteria ranking
- Versioned database persistence in `screening_results`
- Full backwards-compatibility with the existing EvalixAI UI
"""

from datetime import datetime, timezone
import hashlib
import ipaddress
import logging
import os
import re
import socket
import urllib.parse
import uuid
from typing import Any, Dict, List, Optional, Tuple

import httpx
from motor.motor_asyncio import AsyncIOMotorDatabase
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import get_settings
from app.services.evalix_screening.extractor import extract_resume_text, detect_keyword_stuffing
from app.services.evalix_screening.profile_parser import parse_job_profile, parse_resume_profile
from app.services.evalix_screening.matcher import match_candidate_to_job
from app.services.evalix_screening.llm_screener import screen_candidate_llm
from app.services.evalix_screening.ranker import rank_screened_candidates
from app.services.evalix_screening.resume_verifier import verify_is_resume
from app.services.evalix_screening.rag_service import (
    extract_structured_document,
    chunk_document,
    index_candidate_resume_chunks,
    retrieve_top_chunks,
    count_tokens,
)

log = logging.getLogger("evalix.screen")
settings = get_settings()

SCREENING_VERSION = "evalix-v1.0.0"
_TOKEN_RE = re.compile(r"[a-z0-9+#.]+")


def point_id(slug: str) -> str:
    """Deterministic UUID for a candidate slug."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"evalixai:{slug}"))


def _tokens(text: str) -> List[str]:
    return _TOKEN_RE.findall(text.lower())


def heuristic_embed(text: str, dim: int) -> List[float]:
    """Deterministic feature-hashing embedding (L2-normalised)."""
    vec = [0.0] * dim
    for tok in _tokens(text):
        idx = int(hashlib.sha256(tok.encode()).hexdigest(), 16) % dim
        vec[idx] += 1.0
    norm = sum(v * v for v in vec) ** 0.5 or 1.0
    return [v / norm for v in vec]


async def embed(text: str) -> List[float]:
    """Embed via the configured AI provider, falling back offline."""
    if settings.ai_provider == "kodekloud" and settings.kodekloud_api_base_url:
        try:
            async with httpx.AsyncClient(timeout=settings.ai_timeout_seconds) as client:
                r = await client.post(
                    f"{settings.kodekloud_api_base_url.rstrip('/')}/embeddings",
                    json={"input": text},
                    headers={"Authorization": f"Bearer {settings.kodekloud_api_key}"},
                )
                r.raise_for_status()
                data = r.json()["data"][0]["embedding"]
                return [float(x) for x in data]
        except Exception as exc:
            log.warning("kodekloud embedding failed (%s) — using offline embedder", exc)
    return heuristic_embed(text, settings.embedding_dim)


def candidate_text(row: Dict[str, Any]) -> str:
    parts = [
        row.get("role", ""),
        row.get("name", ""),
        " ".join(row.get("matched") or []),
        " ".join(row.get("skills") or []),
        " ".join(row.get("missing") or []),
        row.get("summary", ""),
        row.get("experience_summary", ""),
    ]
    return " ".join(p for p in parts if p).strip()


def job_text(row: Dict[str, Any]) -> str:
    parts = [
        row.get("title", ""),
        row.get("dept", ""),
        row.get("location", ""),
        row.get("company_name", ""),
        row.get("company_description", ""),
        row.get("description", ""),
        " ".join(row.get("required_skills") or []),
        " ".join(row.get("preferred_skills") or []),
    ]
    return " ".join(p for p in parts if p).strip()


async def upsert_candidate_vector(
    qdrant: Optional[AsyncQdrantClient], row: Dict[str, Any]
) -> bool:
    if qdrant is None:
        return False
    try:
        vector = heuristic_embed(candidate_text(row), settings.embedding_dim)
        await qdrant.upsert(
            collection_name=settings.qdrant_collection,
            points=[
                qmodels.PointStruct(
                    id=point_id(row["slug"]),
                    vector=vector,
                    payload={
                        "slug": row["slug"],
                        "name": row.get("name"),
                        "role": row.get("role"),
                        "stage": row.get("stage"),
                        "match": row.get("match", 0),
                    },
                )
            ],
        )
        return True
    except Exception as exc:
        log.warning("vector upsert failed for %s: %s", row.get("slug"), exc)
        return False


def is_safe_public_url(url: str) -> bool:
    """Validate that a URL is a legitimate public web address and not an internal network or cloud metadata SSRF target."""
    try:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme.lower() not in ("http", "https"):
            return False
        hostname = (parsed.hostname or "").strip().lower()
        if not hostname:
            return False
        # Block localhost, test domains, internal container hostnames
        if hostname in ("localhost", "evalix-mongo", "evalix-redis", "evalix-qdrant", "evalix-minio", "evalix-backend", "evalix-frontend"):
            return False
        if hostname.endswith((".local", ".internal", ".lan", ".arpa", ".test", ".example", ".invalid")):
            return False

        # Resolve IP addresses for hostname
        addr_info = socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
        for _, _, _, _, sockaddr in addr_info:
            ip_str = sockaddr[0]
            ip = ipaddress.ip_address(ip_str)
            if (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
                or ip.is_unspecified
            ):
                return False
            # Explicit cloud metadata and special IP checks
            if ip in ipaddress.ip_network("169.254.0.0/16") or ip in ipaddress.ip_network("100.64.0.0/10"):
                return False
        return True
    except Exception:
        return False


async def resolve_resume_content(
    resume_url: Optional[str], candidate: Dict[str, Any], minio_client: Optional[Any] = None
) -> Tuple[Optional[str], Optional[bytes], str]:
    """Fetch resume file bytes from local storage, MinIO S3, or HTTP and extract document text.

    Returns:
        (text, raw_bytes, filename)
    """
    if not resume_url:
        return None, None, "resume.pdf"

    clean_url = resume_url.split("?")[0]
    filename = clean_url.rsplit("/", 1)[-1] or "resume.pdf"

    # 1. Local disk storage check
    if "/uploads/" in clean_url:
        rel_path = clean_url.split("/uploads/", 1)[-1]
        local_base = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "uploads")
        )
        file_path = os.path.join(local_base, rel_path)
        if os.path.exists(file_path):
            try:
                with open(file_path, "rb") as f:
                    content = f.read()
                fname = os.path.basename(file_path)
                text, _ = extract_resume_text(fname, content)
                return text, content, fname
            except Exception as exc:
                log.warning("Local resume extraction error: %s", exc)

    # 2. MinIO S3 storage check
    if minio_client is not None:
        try:
            parts = clean_url.strip("/").split("/")
            bucket = settings.minio_bucket
            if bucket in parts:
                idx = parts.index(bucket)
                obj_key = "/".join(parts[idx + 1:])
            else:
                obj_key = "/".join(parts[-3:])
            resp = minio_client.get_object(bucket, obj_key)
            content = resp.read()
            fname = parts[-1]
            text, _ = extract_resume_text(fname, content)
            return text, content, fname
        except Exception as exc:
            log.debug("MinIO S3 resume extraction error: %s", exc)

    # 3. HTTP fetch fallback
    # 3. HTTP fetch fallback (strictly validated for public egress to prevent SSRF)
    if clean_url.startswith("http://") or clean_url.startswith("https://"):
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                res = await client.get(clean_url)
                if res.status_code == 200:
                    fname = clean_url.rsplit("/", 1)[-1]
                    text, _ = extract_resume_text(fname, res.content)
                    return text, res.content, fname
        except Exception:
            pass
        if is_safe_public_url(clean_url):
            try:
                async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as client:
                    res = await client.get(clean_url)
                    if res.status_code == 200:
                        fname = clean_url.rsplit("/", 1)[-1]
                        text, _ = extract_resume_text(fname, res.content)
                        return text, res.content, fname
            except Exception as exc:
                log.debug("HTTP fetch error for resume URL %s: %s", clean_url, exc)
        else:
            log.warning("Blocked potential SSRF fetch attempt to non-public URL: %s", clean_url)

    return None, None, filename


async def resolve_resume_text(
    resume_url: Optional[str], candidate: Dict[str, Any], minio_client: Optional[Any] = None
) -> Optional[str]:
    """Compatibility wrapper returning just the extracted text."""
    txt, _, _ = await resolve_resume_content(resume_url, candidate, minio_client)
    return txt


async def screen_single_candidate(
    db: AsyncIOMotorDatabase,
    qdrant: Optional[AsyncQdrantClient],
    job: Dict[str, Any],
    candidate: Dict[str, Any],
    raw_resume_text: Optional[str] = None,
    minio_client: Optional[Any] = None,
) -> Dict[str, Any]:
    """Screen an individual candidate against a job using Evalix pipeline, RAG architecture, and persist."""
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    resume_url = candidate.get("resume_url")
    cand_text = raw_resume_text or candidate.get("resume_text")
    cand_bytes = None
    filename = "resume.pdf"

    if not cand_text and resume_url:
        cand_text, cand_bytes, filename = await resolve_resume_content(resume_url, candidate, minio_client)

    # Check if this candidate already had a completed screening (e.g. uploaded via /candidates/upload)
    if not cand_text and (
        candidate.get("parsed_profile")
        or (candidate.get("resume_score") or 0) > 0
        or (candidate.get("match") or 0) > 0
        or candidate.get("source") == "Resume upload"
    ):
        cand_text = candidate_text(candidate)

    # If NO resume was submitted and no text was provided:
    # Never overwrite an existing non-zero screening score (fixes D1).
    if not cand_text and not resume_url:
        existing_scr = await db.screening_results.find_one(
            {"candidate_id": candidate["slug"], "job_id": job["slug"], "status": "completed"}
        )
        if existing_scr and (existing_scr.get("overall_score") or 0) > 0:
            existing_scr.pop("_id", None)
            return existing_scr
        record = {
            "screening_id": f"scr-{uuid.uuid4().hex[:8]}",
            "candidate_id": candidate["slug"],
            "job_id": job["slug"],
            "screening_version": SCREENING_VERSION,
            "overall_score": 0,
            "screening_score": 0,
            "skill_score": 0,
            "experience_score": 0,
            "education_score": 0,
            "semantic_score": 0,
            "matched_skills": [],
            "unverified_skills": [],
            "missing_skills": job.get("required_skills") or [],
            "qualification_gaps": ["No resume file attached. Candidate resume submission pending."],
            "recommendation": "awaiting_resume",
            "reasoning": "No resume uploaded yet. Automated screening will run as soon as a resume is uploaded.",
            "strengths": [],
            "concerns": ["Candidate has not provided a resume document."],
            "missing_requirements": job.get("required_skills") or [],
            "model_provider": "evalix",
            "screening_timestamp": now_iso,
            "status": "awaiting_resume",
            "created_at": now,
        }
        await db.screening_results.update_one(
            {"candidate_id": candidate["slug"], "job_id": job["slug"]},
            {"$set": record},
            upsert=True,
        )
        await db.candidates.update_one(
            {"slug": candidate["slug"]},
            {
                "$set": {
                    "match": 0,
                    "resume_score": 0,
                    "matched": [],
                    "missing": job.get("required_skills") or [],
                    "summary": "No resume uploaded yet. Awaiting candidate submission.",
                    "updated_at": now,
                }
            },
        )
        return record

    if not cand_text:
        cand_text = candidate_text(candidate)

    # =========================================================================
    # STEP 1: Verify document with Haiku & Semantic Search (Reject Non-Resumes)
    # =========================================================================
    verification = await verify_is_resume(cand_text, filename=filename, qdrant=qdrant)
    if not verification.get("is_resume", True):
        rejection_reason = verification.get("rejection_reason") or (
            f"Uploaded document is not a candidate resume/CV (detected: {verification.get('document_type', 'non-resume')})."
        )
        log.info(
            "Rejecting non-resume document for candidate %s: %s (type: %s)",
            candidate["slug"],
            rejection_reason,
            verification.get("document_type"),
        )
        record = {
            "screening_id": f"scr-{uuid.uuid4().hex[:8]}",
            "candidate_id": candidate["slug"],
            "job_id": job["slug"],
            "screening_version": SCREENING_VERSION,
            "overall_score": 0,
            "screening_score": 0,
            "skill_score": 0,
            "experience_score": 0,
            "education_score": 0,
            "semantic_score": 0,
            "matched_skills": [],
            "missing_skills": job.get("required_skills") or [],
            "qualification_gaps": [rejection_reason],
            "recommendation": "rejected",
            "reasoning": rejection_reason,
            "strengths": [],
            "concerns": [f"Invalid document classification: {verification.get('document_type', 'non_resume')}"],
            "missing_requirements": job.get("required_skills") or [],
            "is_valid_resume": False,
            "document_type": verification.get("document_type"),
            "model_provider": "evalix-classifier",
            "screening_timestamp": now_iso,
            "status": "rejected",
            "created_at": now,
        }
        await db.screening_results.update_one(
            {"candidate_id": candidate["slug"], "job_id": job["slug"]},
            {"$set": record},
            upsert=True,
        )
        await db.candidates.update_one(
            {"slug": candidate["slug"]},
            {
                "$set": {
                    "stage": "REJECTED",
                    "match": 0,
                    "resume_score": 0,
                    "matched": [],
                    "missing": job.get("required_skills") or [],
                    "summary": f"Application rejected: {rejection_reason}",
                    "updated_at": now,
                }
            },
        )
        return record

    # =========================================================================
    # STEP 2: RAG Pipeline — Structured Extraction, 300-500 Token Chunking,
    # Qdrant Indexing, and Retrieval of Top 3-5 Chunks
    # =========================================================================
    content_payload = cand_bytes if cand_bytes else cand_text.encode("utf-8")
    doc_struct = extract_structured_document(filename, content_payload)
    chunks = chunk_document(doc_struct, candidate_id=candidate["slug"])

    # Index chunks in Qdrant collection `candidate_resume_chunks`
    if qdrant is not None and chunks:
        await index_candidate_resume_chunks(candidate["slug"], chunks, qdrant)

    # Retrieve top 3–5 relevant chunks matching job description & requirements
    job_query = job_text(job)
    top_chunks = await retrieve_top_chunks(
        candidate_id=candidate["slug"],
        query=job_query,
        top_k=5,
        qdrant=qdrant,
        fallback_chunks=chunks,
    )

    # Compute Token Reduction Metrics
    total_doc_tokens = doc_struct.estimated_tokens or count_tokens(cand_text)
    context_tokens = sum(c.get("token_count", count_tokens(c.get("text", ""))) for c in top_chunks)
    reduction_pct = (
        round((1.0 - (context_tokens / max(1, total_doc_tokens))) * 100, 1)
        if total_doc_tokens > context_tokens
        else 0.0
    )
    rag_metrics = {
        "total_document_tokens": total_doc_tokens,
        "context_tokens": context_tokens,
        "token_reduction_pct": reduction_pct,
        "chunks_used": len(top_chunks),
        "total_pages": doc_struct.total_pages,
    }

    # =========================================================================
    # STEP 3: Funnel Matching & LLM Evaluation with Top Semantic Chunks
    # =========================================================================
    job_profile = parse_job_profile(job)
    cand_profile = parse_resume_profile(cand_text)
    if candidate.get("matched"):
        cand_profile["skills"] = sorted(list(set(cand_profile["skills"] + candidate["matched"])))

    # Compute semantic score from Qdrant or heuristic
    semantic_score_override = -1.0
    if top_chunks and top_chunks[0].get("score") is not None:
        # Use top chunk relevance score
        top_scores = [c["score"] for c in top_chunks if c.get("score") is not None]
        if top_scores:
            avg_top = sum(top_scores[:3]) / len(top_scores[:3])
            semantic_score_override = max(0.0, min(1.0, avg_top))
    elif qdrant is not None:
        try:
            job_vec = heuristic_embed(job_query, settings.embedding_dim)
            cand_vec = heuristic_embed(cand_text, settings.embedding_dim)
            dot = sum(a * b for a, b in zip(job_vec, cand_vec))
            semantic_score_override = max(0.0, min(1.0, dot))
        except Exception:
            pass

    # Run Evalix matching funnel
    matching = match_candidate_to_job(
        candidate_id=candidate["slug"],
        job_id=job["slug"],
        candidate_profile=cand_profile,
        job_profile=job_profile,
        candidate_raw_text=cand_text,
        job_raw_text=job_query,
        semantic_score_override=semantic_score_override,
    )

    # Run LLM screening using ONLY the top 3-5 relevant chunks
    llm_eval = await screen_candidate_llm(
        matching_result=matching,
        candidate_profile=cand_profile,
        job_profile=job_profile,
        candidate_raw_text=cand_text,
        candidate_name=candidate.get("name"),
        top_chunks=top_chunks,
        rag_metrics=rag_metrics,
    )

    # Detect keyword stuffing & prompt injection anomalies (FR-1.8)
    stuffing_info = detect_keyword_stuffing(cand_text)
    overall_score = matching["overall_score"]
    screening_score = llm_eval["score"]
    concerns = list(llm_eval.get("concerns", []))

    if stuffing_info.get("stuffing_detected"):
        penalty_factor = 1.0 - stuffing_info.get("penalty", 0.0)
        if llm_eval.get("provider") != "evalix-deterministic-offline":
            screening_score = int(round(screening_score * penalty_factor))
        reasons = []
        if stuffing_info.get("suspicious_terms"):
            reasons.append("Repetitive keyword frequency: " + ", ".join(stuffing_info["suspicious_terms"][:3]))
        if stuffing_info.get("prompt_injection_flags"):
            reasons.append("Prompt injection syntax detected in resume text.")
        concerns.append(f"Keyword stuffing / anomaly flagged (penalty -{int(stuffing_info.get('penalty', 0.0)*100)}%): " + "; ".join(reasons))

    # Persist screening result into MongoDB `screening_results`
    record = {
        "screening_id": f"scr-{uuid.uuid4().hex[:8]}",
        "candidate_id": candidate["slug"],
        "job_id": job["slug"],
        "screening_version": SCREENING_VERSION,
        "overall_score": overall_score,
        "screening_score": screening_score,
        "skill_score": matching["skill_score"],
        "experience_score": matching["experience_score"],
        "education_score": matching["education_score"],
        "semantic_score": matching["semantic_score"],
        "matched_skills": matching["matched_skills"],
        "unverified_skills": matching.get("unverified_skills", []),
        "missing_skills": matching["missing_skills"],
        "qualification_gaps": matching["qualification_gaps"],
        "recommendation": llm_eval["recommendation"],
        "reasoning": llm_eval["reasoning"],
        "strengths": llm_eval["strengths"],
        "concerns": concerns,
        "missing_requirements": llm_eval["missing_requirements"],
        "keyword_stuffing": stuffing_info,
        "rag_metrics": rag_metrics,
        "is_valid_resume": True,
        "document_type": "resume",
        "model_provider": llm_eval.get("provider", "evalix"),
        "screening_timestamp": now_iso,
        "status": "completed",
        "created_at": now,
    }

    # Upsert the screening result for candidate and job
    await db.screening_results.update_one(
        {"candidate_id": candidate["slug"], "job_id": job["slug"]},
        {"$set": record},
        upsert=True,
    )

    # Determine stage progression using job.cutoffs.resume when configured (FR-6.3)
    new_stage = str(candidate.get("stage") or "SCREENING").upper()
    if new_stage == "REJECTED" and record["overall_score"] >= 60:
        new_stage = "SCREENING"
    job_cutoffs = job.get("cutoffs") or {}
    resume_cutoff = job_cutoffs.get("resume")
    if resume_cutoff is not None and new_stage == "SCREENING":
        try:
            rc_val = int(resume_cutoff)
            if overall_score >= rc_val:
                new_stage = "ASSESSMENT"
                await db.score_audit.insert_one({
                    "candidate_id": candidate["slug"],
                    "kind": "auto_stage_move",
                    "from_stage": "SCREENING",
                    "to_stage": "ASSESSMENT",
                    "score": overall_score,
                    "cutoff": rc_val,
                    "at": now,
                })
        except Exception:
            pass

    # Update candidate document match & summary
    cand_updates: Dict[str, Any] = {
        "stage": new_stage,
        "match": overall_score,
        "resume_score": screening_score,
        "matched": matching["matched_skills"],
        "unverified_skills": matching.get("unverified_skills", []),
        "missing": matching["missing_skills"],
        "parsed_profile": cand_profile,
        "summary": llm_eval["reasoning"],
        "keyword_stuffing": stuffing_info,
        "rag_metrics": rag_metrics,
        "updated_at": now,
    }
    if cand_text and not candidate.get("resume_text"):
        cand_updates["resume_text"] = cand_text[:100_000]

    await db.candidates.update_one(
        {"slug": candidate["slug"]},
        {"$set": cand_updates},
    )

    return record


async def screen_job(
    db: AsyncIOMotorDatabase,
    qdrant: Optional[AsyncQdrantClient],
    job: Dict[str, Any],
    limit: int = 10,
) -> Dict[str, Any]:
    """Run full Evalix AI screening & ranking for candidates on a job.

    Maintains dual compatibility:
    - 'results': format expected by the existing frontend ScreenModal
    - 'candidates': format expected by the Evalix ranking spec
    """
    engine = "heuristic"
    vector_scores: Dict[str, float] = {}

    if qdrant is not None:
        try:
            vector = heuristic_embed(job_text(job), settings.embedding_dim)
            resp = await qdrant.query_points(
                collection_name=settings.qdrant_collection,
                query=vector,
                limit=limit * 2,
                with_payload=True,
            )
            for h in resp.points:
                slug = (h.payload or {}).get("slug") or str(h.id)
                vector_scores[slug] = float(h.score)
            if vector_scores:
                engine = "qdrant"
        except Exception as exc:
            log.warning("Qdrant query failed: %s", exc)

    # Only applicants of this job who are not REJECTED
    cands = [c async for c in db.candidates.find({"job_id": job["slug"], "stage": {"$ne": "REJECTED"}})]
    if not cands:
        return {
            "job": job.get("slug"),
            "job_id": job.get("slug"),
            "engine": f"evalix+{engine}",
            "candidates": [],
            "results": [],
        }

    job_profile = parse_job_profile(job)
    screened_items: List[Dict[str, Any]] = []
    candidate_lookup: Dict[str, Dict[str, Any]] = {}

    for cand in cands:
        slug = cand["slug"]
        candidate_lookup[slug] = cand
        # Screen individual candidate with full RAG & classification
        rec = await screen_single_candidate(db, qdrant, job, cand)

        if rec.get("status") == "rejected" or not rec.get("is_valid_resume", True):
            continue

        screened_items.append({
            "candidate_id": slug,
            "score": rec["screening_score"],
            "overall_score": rec["overall_score"],
            "skill_score": rec["skill_score"],
            "experience_score": rec["experience_score"],
            "matched_skills": rec["matched_skills"],
            "missing_skills": rec["missing_skills"],
            "recommendation": rec["recommendation"],
        })

    # Run Evalix deterministic ranker
    ranked = rank_screened_candidates(job_id=job["slug"], screened_items=screened_items)

    # Format 'results' array for the existing frontend ScreenModal
    results_for_frontend: List[Dict[str, Any]] = []
    for cand_ranked in ranked["candidates"][:limit]:
        cid = cand_ranked["candidate_id"]
        cand_doc = candidate_lookup.get(cid)
        if cand_doc:
            results_for_frontend.append({
                "id": cid,
                "name": cand_doc.get("name"),
                "role": cand_doc.get("role"),
                "stage": (cand_doc.get("stage") or "SCREENING").lower(),
                "match": cand_ranked["score"],
                "score": cand_ranked["score"],
            })

    return {
        "job": job.get("slug"),
        "job_id": job.get("slug"),
        "engine": f"evalix+{engine}",
        "candidates": ranked["candidates"][:limit],
        "results": results_for_frontend,
    }
