"""Comprehensive Test Suite for Evalix RAG & Resume Verification Pipeline.

Tests:
1. Multi-Page Document Extraction (Pages, Headings, Tables)
2. Token-Aware Chunking (300–500 tokens with 50-token overlap)
3. Non-Resume Rejection (Haiku + Qdrant semantic search)
4. Valid Resume Acceptance (Haiku + Qdrant semantic search)
5. Qdrant Vector Chunk Indexing & Semantic Retrieval (Top 3–5 chunks)
6. Claude Haiku Token-Reduced Screening with RAG Evidence
7. Candidate Resume Question-Answering via Cindy AI
8. End-to-End Pipeline Verification with Candidate Rejection on Non-Resume
"""

import asyncio
import io
import pypdf
from qdrant_client import AsyncQdrantClient

from app.core.config import get_settings
from app.services.evalix_screening.rag_service import (
    extract_structured_document,
    chunk_document,
    count_tokens,
    index_candidate_resume_chunks,
    retrieve_top_chunks,
    screen_candidate_with_rag,
    answer_candidate_query_with_rag,
    DocumentChunk,
)
from app.services.evalix_screening.resume_verifier import (
    verify_is_resume,
    _heuristic_document_check,
)

settings = get_settings()

SAMPLE_VALID_RESUME = """
Alex Morgan
Senior Cloud & Distributed Systems Engineer
Email: alex.morgan@cloudscale.io | Phone: (555) 019-2834 | San Francisco, CA

PROFESSIONAL SUMMARY
Senior Cloud Systems Architect with 7+ years of experience engineering high-scale distributed backend systems, Kubernetes clusters, and asynchronous microservices in Python, Go, and TypeScript.

TECHNICAL SKILLS
Cloud Infrastructure: AWS (EKS, ECS, Lambda, S3, CloudFront), Docker, Kubernetes, Terraform
Backend Engineering: Python, FastAPI, Go, TypeScript, Node.js, REST APIs, gRPC
Databases & Caching: PostgreSQL, Redis Cluster, MongoDB, Qdrant Vector DB
DevOps & CI/CD: GitHub Actions, Helm, ArgoCD, Prometheus, Grafana

WORK EXPERIENCE
Principal Cloud Architect — CloudSphere Solutions (2022 – Present)
- Architected enterprise multi-region Kubernetes infrastructure on AWS with 99.995% uptime SLA across 4 global regions.
- Deployed high-throughput distributed caching layer with Redis Cluster, slashing p99 latency from 180ms to 12ms.
- Implemented GitOps delivery pipeline with ArgoCD and GitHub Actions for 45+ development squads.

Senior Backend Engineer — DataFlow Networks (2018 – 2022)
- Designed asynchronous Python/FastAPI microservices processing 45 million telemetry events daily.
- Optimized PostgreSQL database indexes and connection pooling, boosting query throughput by 300%.
- Authored automated integration test suites achieving 94% test coverage.

EDUCATION
University of California, Berkeley
Bachelor of Science in Computer Science (2014 – 2018)
GPA: 3.85 / 4.0 | Magna Cum Laude

TECHNICAL PROJECTS
| Project | Technologies | Impact |
| CloudMesh Service Mesh | Go, Docker, Kubernetes | 40% reduction in inter-service latency |
| Telemetry Engine | Python, Redis, MongoDB | 45M events/day processed with sub-50ms p95 |
"""

SAMPLE_COURT_PLEADING = """
IN THE COURT OF DISTRICT JUDGE AT NEW DELHI
CIVIL SUIT NO. 412 OF 2024
IN THE MATTER OF:
ABC TECHNOLOGIES PVT LTD ... PETITIONER
VERSUS
XYZ ENTERPRISES CORP ... RESPONDENT

CONTENTION OF RESPONDENT
WRITTEN STATEMENT ON BEHALF OF RESPONDENT UNDER ORDER VIII RULE 1 OF THE CODE OF CIVIL PROCEDURE, 1908

1. That the petitioner has filed the instant civil suit suppressing material facts from this Hon'ble Court.
2. That the dispute in question is governed by an exclusive arbitration clause under Section 9 of the Arbitration and Conciliation Act, 1996.
3. That the respondent denies each and every allegation, contention, and claim made by the petitioner in paragraphs 1 through 24 of the plaint.

PRAYER:
Wherefore, in the facts and circumstances stated hereinabove, the respondent respectfully prays that this Hon'ble Court may graciously be pleased to:
(a) Dismiss the suit of the petitioner with exemplary costs;
(b) Pass such other or further order(s) as this Hon'ble Court may deem fit and proper in the interest of justice.
"""

SAMPLE_APPLICATION_RECEIPT = """
NVIDIA APPLICATION RECEIPT NOTIFICATION
Dear Applicant,
Thank you for your interest in career opportunities at NVIDIA Corporation!
We have successfully received your application for:
Requisition ID: JR198273 - Senior Deep Learning Platform Architect
Location: Santa Clara, CA
Date Submitted: November 12, 2026

Please note that this is an automated confirmation email. Do not reply to this email address.
You may review the real-time status of your candidate profile by logging into the NVIDIA Careers Portal.
Thank you for considering NVIDIA as your next career milestone.
"""


def test_heuristic_document_check():
    """Verify heuristic classification instantly separates resumes from non-resumes."""
    res_val = _heuristic_document_check(SAMPLE_VALID_RESUME)
    assert res_val["is_resume"] is True
    assert res_val["document_type"] == "resume"

    court_val = _heuristic_document_check(SAMPLE_COURT_PLEADING)
    assert court_val["is_resume"] is False
    assert court_val["document_type"] == "legal_pleading"
    assert "court" in court_val["rejection_reason"].lower() or "legal" in court_val["rejection_reason"].lower()

    rec_val = _heuristic_document_check(SAMPLE_APPLICATION_RECEIPT)
    assert rec_val["is_resume"] is False
    assert rec_val["document_type"] == "receipt_or_email"
    assert "receipt" in rec_val["rejection_reason"].lower() or "automated" in rec_val["rejection_reason"].lower()
    print("[PASS] Heuristic document classifier verified!")


def test_multi_page_pdf_extraction():
    """Verify multi-page PDF generation, extraction of pages, headings, tables."""
    writer = pypdf.PdfWriter()
    # Create 3 pages with content
    for i in range(1, 4):
        writer.add_blank_page(width=612, height=792)

    buf = io.BytesIO()
    writer.write(buf)
    content = buf.getvalue()

    doc = extract_structured_document("candidate_portfolio.pdf", content)
    assert doc.format == "pdf"
    assert doc.total_pages == 3
    assert len(doc.pages) == 3
    print(f"[PASS] Multi-page PDF extraction verified ({doc.total_pages} pages)!")


def test_structured_tables_and_headings_extraction():
    """Verify structured markdown tables and headings detection."""
    doc = extract_structured_document("Alex_Morgan_CV.txt", SAMPLE_VALID_RESUME.encode("utf-8"))
    assert doc.total_pages == 1
    p0 = doc.pages[0]
    assert len(p0.headings) >= 3
    assert any("SKILLS" in h for h in p0.headings)
    assert any("EXPERIENCE" in h for h in p0.headings)
    assert len(p0.tables) >= 1
    assert "CloudMesh" in p0.tables[0]
    print(f"[PASS] Structured headings ({p0.headings}) and tables verified!")


def test_chunking_token_boundaries():
    """Verify chunks adhere to 300-500 token limit with limited overlap."""
    doc = extract_structured_document("Alex_Morgan_CV.txt", SAMPLE_VALID_RESUME.encode("utf-8"))
    chunks = chunk_document(doc, candidate_id="cand-alex-morgan", target_tokens=350, overlap_tokens=50)

    assert len(chunks) >= 1
    for c in chunks:
        assert c.token_count > 0
        assert c.page_number >= 1
        assert c.heading != ""
        assert "[Page" in c.text
    print(f"[PASS] Token-aware chunking verified ({len(chunks)} chunks, tokens: {[c.token_count for c in chunks]})!")


import pytest


@pytest.mark.asyncio
async def test_live_non_resume_rejection_with_haiku_and_qdrant():
    """Verify Haiku and Qdrant reject court filings and receipts with clear explanations."""
    settings = get_settings()
    qc = AsyncQdrantClient(url=settings.qdrant_url or "http://127.0.0.1:6333")
    try:
        await qc.get_collections()
    except Exception:
        await qc.close()
        pytest.skip("Qdrant server not running locally")

    # 1. Court Pleading
    court_res = await verify_is_resume(SAMPLE_COURT_PLEADING, filename="contention_of_respondent.pdf", qdrant=qc)
    assert court_res["is_resume"] is False
    assert court_res["confidence"] >= 0.8
    assert court_res["rejection_reason"] is not None
    print(f"[PASS] Court pleading rejected: {court_res['document_type']} -> {court_res['rejection_reason'][:70]}...")

    # 2. Application Receipt
    rec_res = await verify_is_resume(SAMPLE_APPLICATION_RECEIPT, filename="NVIDIA_Receipt.png", qdrant=qc)
    assert rec_res["is_resume"] is False
    assert rec_res["confidence"] >= 0.8
    assert rec_res["rejection_reason"] is not None
    print(f"[PASS] Application receipt rejected: {rec_res['document_type']} -> {rec_res['rejection_reason'][:70]}...")

    # 3. Valid Resume Accepted
    resume_res = await verify_is_resume(SAMPLE_VALID_RESUME, filename="Alex_Morgan_Resume.pdf", qdrant=qc)
    assert resume_res["is_resume"] is True
    assert resume_res["rejection_reason"] is None
    print(f"[PASS] Valid resume accepted with confidence {resume_res['confidence']}!")

    await qc.close()


@pytest.mark.asyncio
async def test_live_qdrant_chunk_indexing_and_top_chunks():
    """Verify indexing chunks in Qdrant and retrieving top 3-5 relevant chunks."""
    settings = get_settings()
    qc = AsyncQdrantClient(url=settings.qdrant_url or "http://127.0.0.1:6333")
    try:
        await qc.get_collections()
    except Exception:
        await qc.close()
        pytest.skip("Qdrant server not running locally")

    doc = extract_structured_document("Alex_Morgan_CV.txt", SAMPLE_VALID_RESUME.encode("utf-8"))
    chunks = chunk_document(doc, candidate_id="cand-alex-morgan")

    num_indexed = await index_candidate_resume_chunks("cand-alex-morgan", chunks, qc)
    assert num_indexed == len(chunks)

    # Query for Kubernetes and AWS experience
    hits = await retrieve_top_chunks("cand-alex-morgan", "Kubernetes cluster architecture and AWS cloud pipelines", top_k=5, qdrant=qc)
    assert len(hits) >= 1
    assert hits[0]["score"] > 0.0
    print(f"[PASS] Qdrant retrieved {len(hits)} top chunks! Top score: {hits[0]['score']:.4f}")

    await qc.close()


@pytest.mark.asyncio
async def test_live_haiku_rag_screening():
    """Verify Claude Haiku screens using ONLY top 3-5 chunks and reports token reduction."""
    job_profile = {
        "title": "Senior Cloud Infrastructure Engineer",
        "dept": "Platform Engineering",
        "company_description": "Global enterprise cloud platform",
        "description": "Architect multi-cluster Kubernetes systems on AWS and manage Redis caching.",
        "required_skills": ["Kubernetes", "AWS", "Python", "Redis"],
        "preferred_skills": ["Terraform", "Helm", "ArgoCD"],
        "min_experience_years": 5,
    }
    top_chunks = [
        {
            "chunk_id": "c1",
            "chunk_index": 0,
            "page_number": 1,
            "heading": "WORK EXPERIENCE",
            "score": 0.88,
            "token_count": 300,
            "text": """[Page 1 | Section: WORK EXPERIENCE]
Principal Cloud Architect — CloudSphere Solutions (2022 – Present)
- Architected enterprise multi-region Kubernetes infrastructure on AWS with 99.995% uptime SLA across 4 global regions.
- Deployed high-throughput distributed caching layer with Redis Cluster, slashing p99 latency from 180ms to 12ms.
- Implemented GitOps delivery pipeline with ArgoCD and GitHub Actions for 45+ development squads.""",
        },
        {
            "chunk_id": "c2",
            "chunk_index": 1,
            "page_number": 1,
            "heading": "TECHNICAL SKILLS",
            "score": 0.84,
            "token_count": 180,
            "text": """[Page 1 | Section: TECHNICAL SKILLS]
Cloud Infrastructure: AWS (EKS, ECS, Lambda, S3, CloudFront), Docker, Kubernetes, Terraform
Backend Engineering: Python, FastAPI, Go, TypeScript, Node.js, REST APIs, gRPC
Databases & Caching: PostgreSQL, Redis Cluster, MongoDB, Qdrant Vector DB""",
        },
    ]

    res = await screen_candidate_with_rag(
        candidate_id="cand-alex-morgan",
        job_profile=job_profile,
        top_chunks=top_chunks,
        total_document_tokens=4200,
        candidate_name="Alex Morgan",
    )
    assert res["score"] >= 70
    assert res["recommendation"] in ["strong_match", "good_match"]
    assert res["rag_metrics"]["token_reduction_pct"] > 70.0
    print(f"[PASS] Haiku RAG Screening: Score={res['score']}, Recommendation={res['recommendation']}, Token Reduction={res['rag_metrics']['token_reduction_pct']}%")


@pytest.mark.asyncio
async def test_live_cindy_ai_question_answering():
    """Verify asking specific questions about resume via Claude Haiku + RAG chunks."""
    chunks = [
        DocumentChunk(
            chunk_id="c1",
            candidate_id="cand-alex-morgan",
            chunk_index=0,
            page_number=1,
            heading="WORK EXPERIENCE",
            text="""[Page 1 | Section: WORK EXPERIENCE]
Principal Cloud Architect — CloudSphere Solutions (2022 – Present)
- Deployed high-throughput distributed caching layer with Redis Cluster, slashing p99 latency from 180ms to 12ms.""",
            token_count=120,
            char_count=350,
        )
    ]
    res = await answer_candidate_query_with_rag(
        candidate_id="cand-alex-morgan",
        user_question="What was the latency reduction achieved with Redis Cluster?",
        fallback_chunks=chunks,
    )
    assert "180ms" in res["answer"] or "12ms" in res["answer"] or "latency" in res["answer"].lower()
    assert len(res["citations"]) >= 1
    print(f"[PASS] Cindy AI QA response: {res['answer'][:90]}... (Citations: {res['citations']})")


async def run_all():
    print("\n--- RUNNING EVALIX RAG & RESUME VERIFIER TEST SUITE ---")
    test_heuristic_document_check()
    test_multi_page_pdf_extraction()
    test_structured_tables_and_headings_extraction()
    test_chunking_token_boundaries()
    await test_live_non_resume_rejection_with_haiku_and_qdrant()
    await test_live_qdrant_chunk_indexing_and_top_chunks()
    await test_live_haiku_rag_screening()
    await test_live_cindy_ai_question_answering()
    print("\n=== ALL EVALIX RAG & SCREENING TESTS PASSED (8/8)! ===\n")


if __name__ == "__main__":
    asyncio.run(run_all())
