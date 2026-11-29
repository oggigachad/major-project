"""Evalix Profile Parser.

Extracts structured candidate profiles (skills, experience, education, seniority)
and structured job screening profiles (required/preferred skills, min experience, degrees).
"""

import re
from typing import Any, Dict, List, Optional, Set

# Comprehensive tech skill taxonomy
TECH_SKILLS = {
    # Programming Languages
    "Python", "JavaScript", "TypeScript", "Go", "Golang", "Rust", "Java", "C++", "C#", "Ruby",
    "PHP", "Swift", "Kotlin", "Scala", "SQL", "HTML", "CSS", "Bash", "Shell",
    # Frameworks & Libraries
    "React", "React.js", "Next.js", "Vue", "Vue.js", "Angular", "Svelte", "Node.js", "Express",
    "FastAPI", "Django", "Flask", "Spring Boot", "ASP.NET", "Rails", "Ruby on Rails",
    "Tailwind CSS", "Bootstrap", "Redux", "GraphQL", "REST", "RESTful APIs", "gRPC", "WebSocket",
    # Databases & Caching
    "PostgreSQL", "Postgres", "MySQL", "MongoDB", "Redis", "Elasticsearch", "Cassandra",
    "DynamoDB", "SQLite", "Qdrant", "Chroma", "Pinecone", "Milvus", "Neo4j",
    # Cloud & DevOps
    "AWS", "Amazon Web Services", "Azure", "GCP", "Google Cloud", "Docker", "Kubernetes", "K8s",
    "Terraform", "Ansible", "CI/CD", "GitHub Actions", "GitLab CI", "Jenkins", "Linux",
    "Prometheus", "Grafana", "Datadog", "Nginx", "Serverless", "Microservices",
    # AI / ML
    "Machine Learning", "Deep Learning", "NLP", "LLMs", "LangChain", "LlamaIndex",
    "PyTorch", "TensorFlow", "scikit-learn", "Computer Vision", "Hugging Face", "Vector Search",
    # Methodologies & Soft Skills
    "System Design", "Agile", "Scrum", "TDD", "Unit Testing", "Integration Testing",
    "Code Review", "Mentorship", "Problem Solving", "Distributed Systems", "Git"
}

DEGREE_LEVELS = {
    "phd": 4,
    "doctorate": 4,
    "master": 3,
    "masters": 3,
    "ms": 3,
    "msc": 3,
    "mba": 3,
    "bachelor": 2,
    "bachelors": 2,
    "bs": 2,
    "bsc": 2,
    "ba": 2,
    "b.tech": 2,
    "b.e.": 2,
    "associate": 1,
    "diploma": 1,
    "high school": 0,
}


SKILL_SYNONYMS: Dict[str, str] = {
    "python": "Python",
    "python3": "Python",
    "python 3": "Python",
    "python2": "Python",
    "py": "Python",
    "javascript": "JavaScript",
    "js": "JavaScript",
    "es6": "JavaScript",
    "ecmascript": "JavaScript",
    "typescript": "TypeScript",
    "ts": "TypeScript",
    "golang": "Go",
    "go": "Go",
    "react": "React",
    "react.js": "React",
    "reactjs": "React",
    "next.js": "Next.js",
    "nextjs": "Next.js",
    "vue": "Vue",
    "vue.js": "Vue",
    "vuejs": "Vue",
    "vue3": "Vue",
    "node": "Node.js",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "psql": "PostgreSQL",
    "mongo": "MongoDB",
    "mongodb": "MongoDB",
    "amazon web services": "AWS",
    "aws": "AWS",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
    "gcp": "GCP",
    "microsoft azure": "Azure",
    "azure": "Azure",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "kube": "Kubernetes",
    "container orchestration": "Kubernetes",
    "docker": "Docker",
    "containerization": "Docker",
    "containerisation": "Docker",
    "containers": "Docker",
    "containerized": "Docker",
    "ruby on rails": "Rails",
    "rails": "Rails",
    "ror": "Rails",
    "restful apis": "REST",
    "rest api": "REST",
    "rest apis": "REST",
    "restful": "REST",
    "rest": "REST",
    "html5": "HTML",
    "html": "HTML",
    "css3": "CSS",
    "css": "CSS",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "continuous integration": "CI/CD",
    "continuous delivery": "CI/CD",
    "machine learning": "Machine Learning",
    "ml": "Machine Learning",
    "deep learning": "Deep Learning",
    "dl": "Deep Learning",
    "llms": "LLMs",
    "llm": "LLMs",
    "large language models": "LLMs",
    "fastapi": "FastAPI",
    "spring boot": "Spring Boot",
    "springboot": "Spring Boot",
    "tailwind": "Tailwind CSS",
    "tailwindcss": "Tailwind CSS",
    "tailwind css": "Tailwind CSS",
    "c++": "C++",
    "cpp": "C++",
    "c#": "C#",
    "csharp": "C#",
    "scikit-learn": "scikit-learn",
    "sklearn": "scikit-learn",
}


def _normalize_skill(skill: str) -> str:
    s = (skill or "").strip()
    if not s:
        return s
    low = s.lower()
    if low in SKILL_SYNONYMS:
        return SKILL_SYNONYMS[low]
    # Strip trailing version digits e.g. "Python 3.11", "Python3", "Angular 16"
    stripped = re.sub(r"[\s_-]*v?\d+(?:\.\d+)*\+?$", "", low).strip()
    if stripped in SKILL_SYNONYMS:
        return SKILL_SYNONYMS[stripped]
    for canonical in TECH_SKILLS:
        if canonical.lower() == low or canonical.lower() == stripped:
            return canonical
    return s


def extract_skills_from_text(text: str) -> List[str]:
    """Extract recognized technical skills and synonyms from raw resume or job text."""
    found: Set[str] = set()
    text_lower = f" {text.lower()} "

    for skill in TECH_SKILLS:
        skill_clean = skill.lower()
        pattern = rf"(?<![a-zA-Z0-9_#+]){re.escape(skill_clean)}(?![a-zA-Z0-9_#+])"
        if re.search(pattern, text_lower):
            found.add(_normalize_skill(skill))

    for syn, canonical in SKILL_SYNONYMS.items():
        if len(syn) <= 2 and syn not in ("go", "py", "js", "ts", "ml", "dl", "c#"):
            continue
        pattern = rf"(?<![a-zA-Z0-9_#+]){re.escape(syn)}(?:\d+(?:\.\d+)*)?(?![a-zA-Z0-9_#+])"
        if re.search(pattern, text_lower):
            found.add(canonical)

    return sorted(list(found))


def extract_years_of_experience(text: str) -> float:
    """Extract estimated total years of professional experience from text."""
    years = 0.0

    patterns = [
        r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)(?:\s+of)?\s+(?:professional\s+)?experience",
        r"(?:experience|working|worked|career)\s*(?::|-)?\s*(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)",
        r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|leading|working|developing|engineering|in|as)",
    ]
    for pat in patterns:
        matches = re.findall(pat, text, re.IGNORECASE)
        if matches:
            extracted = [float(m) for m in matches if float(m) <= 40]
            if extracted:
                years = max(years, max(extracted))

    current_year = 2026
    date_ranges = re.findall(
        r"\b(20\d{2}|19\d{2})\s*(?:-|–|to)\s*(20\d{2}|present|current)\b",
        text,
        re.IGNORECASE,
    )
    if date_ranges:
        total_span = 0.0
        for start, end in date_ranges:
            start_yr = int(start)
            end_yr = current_year if end.lower() in ("present", "current") else int(end)
            span = max(0, end_yr - start_yr)
            if 0 < span <= 25:
                total_span += span
        if total_span > years:
            years = min(35.0, total_span)

    if years == 0.0 and len(text.strip()) > 100:
        years = 2.0

    return round(years, 1)


def extract_education_level(text: str) -> Dict[str, Any]:
    """Identify candidate highest education degree, numeric level, and institutions (FR-1.2)."""
    text_lower = text.lower()
    highest_level = 0
    degree_name = "Not specified"

    if re.search(r"\b(ph\.?d|doctorate|doctoral)\b", text_lower):
        highest_level = 4
        degree_name = "Ph.D."
    elif re.search(r"\b(master'?s?|m\.?s\.?|msc|mba|m\.?tech)\b", text_lower):
        highest_level = 3
        degree_name = "Master's Degree"
    elif re.search(r"\b(bachelor'?s?|b\.?s\.?|bsc|b\.?tech|b\.?e\.)\b", text_lower):
        highest_level = 2
        degree_name = "Bachelor's Degree"
    elif re.search(r"\b(associate'?s?|diploma)\b", text_lower):
        highest_level = 1
        degree_name = "Associate Degree"

    institutions = extract_institutions(text)
    return {
        "level": highest_level,
        "degree": degree_name,
        "institution": institutions[0] if institutions else None,
        "institutions": institutions,
    }


def extract_contact_info(text: str) -> Dict[str, Optional[str]]:
    """Extract email and phone number from raw resume text (FR-1.2)."""
    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text or "")
    email = email_match.group(0).lower() if email_match else None

    phone: Optional[str] = None
    for pat in (
        r"(?:\+\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b",
        r"\+\d{1,3}[\s.-]?\d{4,5}[\s.-]?\d{4,6}\b",
        r"\b\d{5}[\s.-]?\d{5}\b",
    ):
        for m in re.finditer(pat, text or ""):
            candidate_ph = m.group(0).strip()
            digits = re.sub(r"\D", "", candidate_ph)
            # Exclude 4-digit year ranges like 2019-2023
            if 10 <= len(digits) <= 15 and not re.match(r"^(19|20)\d{2}\D+(19|20)\d{2}$", candidate_ph):
                phone = candidate_ph
                break
        if phone:
            break

    return {"email": email, "phone": phone}


def extract_institutions(text: str) -> List[str]:
    """Extract university / college / institute names from resume text (FR-1.2)."""
    institutions: List[str] = []
    seen: Set[str] = set()
    inst_re = re.compile(
        r"\b([A-Z][A-Za-z0-9&.,'() -]{2,65}?\b(?:University|Institute(?:\s+of\s+[A-Za-z &]+)?|College|School\s+of\s+[A-Za-z &]+|IIT(?:\s+[A-Z][a-z]+)?|NIT(?:\s+[A-Z][a-z]+)?|IIIT(?:\s+[A-Z][a-z]+)?|BITS(?:\s+Pilani)?|MIT|Stanford|Berkeley|Harvard|CMU))\b"
    )
    for line in (text or "").splitlines():
        clean = line.strip()
        if not clean:
            continue
        for m in inst_re.finditer(clean):
            val = re.sub(r"\s+", " ", m.group(1)).strip(" ,-–|•:")
            # Trim leading degree tokens like "B.Tech in Computer Science - " or "B.S. Computer Science, "
            val = re.sub(
                r"^(?:B\.?Tech|M\.?Tech|B\.?S\.?|M\.?S\.?|B\.?E\.?|M\.?B\.?A\.?|Ph\.?D\.?|Bachelor'?s?|Master'?s?)(?:\s+(?:of|in)\s+[A-Za-z &]+)?[\s,–|-]+",
                "",
                val,
                flags=re.IGNORECASE,
            ).strip(" ,-–|•:")
            if len(val) >= 3 and val.lower() not in seen:
                seen.add(val.lower())
                institutions.append(val)
    return institutions[:5]


_ROLE_TITLE_WORDS = (
    "engineer", "developer", "architect", "manager", "lead", "analyst", "scientist",
    "consultant", "intern", "specialist", "director", "designer", "administrator",
    "researcher", "programmer", "sde", "swe", "devops", "fullstack", "full-stack",
    "backend", "frontend",
)


def extract_job_history(text: str) -> List[Dict[str, Any]]:
    """Extract structured work experience / job history entries (employer, title, dates) (FR-1.2)."""
    entries: List[Dict[str, Any]] = []
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    date_pat = re.compile(
        r"((?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+)?(?:19|20)\d{2}\s*(?:-|–|—|to)\s*(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+)?(?:(?:19|20)\d{2}|Present|Current))",
        re.IGNORECASE,
    )

    for idx, line in enumerate(lines):
        if line.startswith(("•", "-", "*")) and len(line) > 70:
            continue
        dm = date_pat.search(line)
        if not dm:
            continue
        dates = dm.group(1).strip()
        # Skip education lines that contain university/degree keywords
        if re.search(r"\b(university|college|institute|b\.?tech|m\.?tech|bachelor|master|ph\.?d|gpa|cgpa|high school)\b", line, re.IGNORECASE):
            continue

        prefix = (line[: dm.start()] + " " + line[dm.end() :]).strip(" -–—|,()•:")
        title = ""
        employer = ""

        if " at " in prefix.lower():
            parts = re.split(r"\s+at\s+", prefix, maxsplit=1, flags=re.IGNORECASE)
            title, employer = parts[0].strip(" ,-|"), parts[1].strip(" ,-|")
        elif any(sep in prefix for sep in (" — ", " – ", " - ", " | ", ", ")):
            parts = [p.strip() for p in re.split(r"\s*(?:—|–|\|| - |,)\s*", prefix) if p.strip()]
            if len(parts) >= 2:
                if any(w in parts[0].lower() for w in _ROLE_TITLE_WORDS):
                    title, employer = parts[0], parts[1]
                else:
                    employer, title = parts[0], parts[1]
            elif len(parts) == 1:
                title = parts[0]
        else:
            title = prefix

        if not employer and idx > 0:
            prev = lines[idx - 1].strip(" •-*")
            if 2 <= len(prev) <= 60 and not date_pat.search(prev) and not prev.endswith(":"):
                employer = prev
        if not title and idx + 1 < len(lines):
            nxt = lines[idx + 1].strip(" •-*")
            if 2 <= len(nxt) <= 60 and any(w in nxt.lower() for w in _ROLE_TITLE_WORDS):
                title = nxt

        if title or employer:
            entries.append({
                "title": title or "Software Engineer",
                "role": title or "Software Engineer",
                "employer": employer or "Company",
                "company": employer or "Company",
                "dates": dates,
            })

    return entries[:10]


def parse_resume_profile(text: str) -> Dict[str, Any]:
    """Parse raw resume text into structured candidate attributes (FR-1.2)."""
    skills = extract_skills_from_text(text)
    years_exp = extract_years_of_experience(text)
    edu = extract_education_level(text)
    contact = extract_contact_info(text)
    institutions = edu.get("institutions") or []
    job_history = extract_job_history(text)

    if years_exp >= 8:
        seniority = "Lead / Principal"
    elif years_exp >= 5:
        seniority = "Senior"
    elif years_exp >= 2:
        seniority = "Mid-Level"
    else:
        seniority = "Junior / Entry"

    return {
        "skills": skills,
        "years_experience": years_exp,
        "education": edu,
        "institution": institutions[0] if institutions else None,
        "institutions": institutions,
        "job_history": job_history,
        "work_history": job_history,
        "experience": job_history,
        "contact": contact,
        "email": contact.get("email"),
        "phone": contact.get("phone"),
        "seniority": seniority,
        "raw_text_length": len(text),
    }


def parse_job_profile(job_doc: Dict[str, Any]) -> Dict[str, Any]:
    """Extract structured screening criteria from a job posting document."""
    title = job_doc.get("title", "")
    dept = job_doc.get("dept", "")
    desc = job_doc.get("description", "") or ""
    text_block = f"{title} {dept} {desc}"

    extracted_skills = extract_skills_from_text(text_block)
    req_skills_assigned = job_doc.get("required_skills") or []
    pref_skills_assigned = job_doc.get("preferred_skills") or []

    if req_skills_assigned:
        required_skills = [_normalize_skill(s) for s in req_skills_assigned]
    else:
        cut = max(1, int(len(extracted_skills) * 0.65))
        required_skills = extracted_skills[:cut] if extracted_skills else ["Python", "System Design"]

    if pref_skills_assigned:
        preferred_skills = [_normalize_skill(s) for s in pref_skills_assigned]
    else:
        cut = max(1, int(len(extracted_skills) * 0.65))
        preferred_skills = extracted_skills[cut:] if len(extracted_skills) > cut else ["Docker", "Testing"]

    min_exp = float(job_doc.get("min_years_experience") or 0.0)
    if min_exp == 0.0:
        exp_match = re.search(r"(\d+)\+?\s*(?:years?|yrs?)", text_block, re.IGNORECASE)
        if exp_match:
            min_exp = float(exp_match.group(1))
        else:
            if any(w in title.lower() for w in ("senior", "sr", "lead", "staff", "principal")):
                min_exp = 5.0
            elif any(w in title.lower() for w in ("junior", "entry", "intern")):
                min_exp = 0.0
            else:
                min_exp = 2.0

    edu_info = extract_education_level(text_block)
    min_edu_level = max(2, edu_info["level"])

    return {
        "title": title,
        "dept": dept,
        "required_skills": required_skills,
        "preferred_skills": preferred_skills,
        "min_experience_years": min_exp,
        "min_education_level": min_edu_level,
        "education_degree": edu_info["degree"],
    }
