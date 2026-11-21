import asyncio
import uuid
from app.core.config import get_settings
from app.db.qdrant import create_qdrant_client
from app.services.screen_service import heuristic_embed
from qdrant_client.http import models as qmodels

settings = get_settings()

ARCHETYPES = [
    {
        "id": "arch-resume-1",
        "label": "RESUME",
        "doc_type": "resume",
        "text": "Curriculum Vitae professional resume summary candidate profile work experience employment history responsibilities accomplishments education university degree bachelor master computer science engineering technical skills programming languages tools projects certifications honors contact email phone",
    },
    {
        "id": "arch-resume-2",
        "label": "RESUME",
        "doc_type": "resume",
        "text": "Senior software engineer backend frontend fullstack developer work history architected microservices REST API Python Go TypeScript React Docker Kubernetes AWS PostgreSQL CI/CD pipelines agile scrum B.S. computer science",
    },
    {
        "id": "arch-resume-3",
        "label": "RESUME",
        "doc_type": "resume",
        "text": "Student university graduate intern candidate resume academic coursework algorithms data structures web development projects hackathons GitHub open source skills Python Java C++ HTML CSS Git education Bachelor of Technology",
    },
    {
        "id": "arch-legal-1",
        "label": "NON_RESUME",
        "doc_type": "legal_pleading",
        "text": "In the court of district judge jurisdiction contention of respondent memorandum of facts legal petition civil suit written statement petitioner respondent plaintiff defendant prayer for relief affidavit section order decree advocate high court legal notice case number arbitration clause",
    },
    {
        "id": "arch-receipt-1",
        "label": "NON_RESUME",
        "doc_type": "invoice_receipt",
        "text": "Tax invoice receipt purchase order bill receipt id transaction date payment method subtotal vat gst sales tax total amount due paid payment date billing address customer details itemized charges unit price thank you for your business order number cashier",
    },
    {
        "id": "arch-email-1",
        "label": "NON_RESUME",
        "doc_type": "application_receipt",
        "text": "Thank you for your application to company job application status confirmed we have received your application candidate requisition id do not reply to this email automated notification application submitted review status careers portal",
    },
    {
        "id": "arch-id-1",
        "label": "NON_RESUME",
        "doc_type": "identity_document",
        "text": "Republic government identity card passport driving license national identification card citizen id social security card date of birth issue date expiry date place of birth card number signature bearer photograph blood group",
    },
]

async def setup_archetypes():
    client = create_qdrant_client()
    if not client:
        print("No Qdrant client")
        return

    coll_name = "resume_archetypes"
    exists = await client.collection_exists(coll_name)
    if not exists:
        await client.create_collection(
            collection_name=coll_name,
            vectors_config=qmodels.VectorParams(
                size=settings.embedding_dim,
                distance=qmodels.Distance.COSINE,
            ),
        )

    points = []
    for arch in ARCHETYPES:
        p_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, arch["id"]))
        vec = heuristic_embed(arch["text"], settings.embedding_dim)
        points.append(
            qmodels.PointStruct(
                id=p_id,
                vector=vec,
                payload={
                    "archetype_id": arch["id"],
                    "label": arch["label"],
                    "document_type": arch["doc_type"],
                    "text_summary": arch["text"][:100],
                },
            )
        )
    await client.upsert(collection_name=coll_name, points=points)
    print("Upserted archetypes to Qdrant successfully!")

    # Test queries
    test_docs = {
        "Court Contention": "BEFORE THE HON DISTRICT COURT AT NEW DELHI IN THE MATTER OF ABC VS XYZ CONTENTION OF RESPONDENT 1. The respondent submits petition is not maintainable under section 9. PRAYER dismiss petition.",
        "Nvidia Receipt": "Thank you for your application to NVIDIA! We have received your application for Senior Deep Learning Software Engineer Req ID JR198273. Date submitted October 14 2026. Do not reply to this email.",
        "Alex Morgan Resume": "Alex Morgan alex.morgan@email.com San Francisco Senior Software Engineer with 6+ years experience in Python Go TypeScript. EXPERIENCE CloudScale Technologies Senior Backend Engineer March 2022 Present. Microservices FastAPI Kafka Redis. EDUCATION UC Berkeley B.S. Computer Science. SKILLS Python Go TypeScript Docker AWS.",
    }

    for name, text in test_docs.items():
        q_vec = heuristic_embed(text, settings.embedding_dim)
        resp = await client.query_points(
            collection_name=coll_name,
            query=q_vec,
            limit=3,
            with_payload=True,
        )
        print(f"\n--- Query: {name} ---")
        for hit in resp.points:
            print(f"Hit: label={hit.payload['label']}, type={hit.payload['document_type']}, score={hit.score:.4f}")

asyncio.run(setup_archetypes())
