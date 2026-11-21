import asyncio
import json
from app.core.ai_client import run_ai_completion

test_cases = [
    {
        "name": "court_contention",
        "text": """BEFORE THE HON'BLE DISTRICT COURT AT NEW DELHI
IN THE MATTER OF:
ABC PVT LTD ... PETITIONER
VERSUS
XYZ CORP ... RESPONDENT
CONTENTION OF RESPONDENT:
1. The respondent humbly submits that the petition is not maintainable under section 9 of the Arbitration and Conciliation Act.
2. The claims made by the petitioner are denied in toto.
PRAYER: Wherefore, it is most respectfully prayed that this Hon'ble Court may be pleased to dismiss the petition with costs.""",
    },
    {
        "name": "nvidia_receipt",
        "text": """Thank you for your application to NVIDIA!
We have received your application for the Senior Deep Learning Software Engineer position (Req ID: JR198273).
Date submitted: October 14, 2026.
You can review the status of your application at our careers portal: https://nvidia.wd5.myworkdayjobs.com/NVIDIAExternalCareerSite
Please do not reply directly to this automated email.""",
    },
    {
        "name": "valid_resume",
        "text": """Alex Morgan
alex.morgan@email.com | (555) 019-2834 | San Francisco, CA | github.com/alexmorgan

SUMMARY
Senior Software Engineer with 6+ years of experience designing and building scalable distributed cloud systems in Python, Go, and TypeScript.

EXPERIENCE
CloudScale Technologies — Senior Backend Engineer
March 2022 – Present | San Francisco, CA
- Architected event-driven microservices handling 50k req/sec with FastAPI, Kafka, and Redis.
- Reduced database query latency by 45% through PostgreSQL indexing and query optimization.

DataSphere Inc — Software Engineer
July 2018 – February 2022 | Sunnyvale, CA
- Developed RESTful APIs using Python, Django, and AWS ECS.
- Implemented CI/CD pipelines with GitHub Actions and Docker.

EDUCATION
University of California, Berkeley — B.S. in Computer Science (2014 – 2018)

SKILLS
Python, Go, TypeScript, FastAPI, Docker, Kubernetes, AWS, PostgreSQL, Redis, Git""",
    },
]

for tc in test_cases:
    prompt = f"""You are an expert document classifier for an autonomous recruitment platform.
Analyze the following document text and determine whether it is genuinely a Candidate Resume / Curriculum Vitae (CV) or a non-resume document (such as a legal pleading, court filing, invoice, receipt, application confirmation email, identity card, essay, or non-resume text).

Document Text:
<document_text>
{tc['text']}
</document_text>

Return strictly a JSON object with this schema:
{{
  "is_resume": boolean,
  "confidence": float between 0.0 and 1.0,
  "document_type": string (e.g. "resume", "cv", "legal_pleading", "application_receipt", "invoice", "other"),
  "rejection_reason": string or null,
  "detected_candidate_name": string or null
}}"""
    try:
        resp = run_ai_completion([{"role": "user", "content": prompt}], model="claude-haiku-5-5")
        print(f"=== {tc['name']} ===")
        print(resp)
    except Exception as exc:
        print(f"Error on {tc['name']}: {exc}")
