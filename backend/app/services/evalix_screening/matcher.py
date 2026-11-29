"""Evalix Candidate ↔ Job Matching Pipeline.

Computes multi-dimensional match scores:
- Skill match (required + preferred overlap, weighted by experience/project context)
- Experience match (years vs requirement)
- Education match (degree vs requirement)
- Semantic similarity (lexical / vector embedding overlap)
- Qualification gap analysis
- Composite overall match score
"""

import re
from typing import Any, Dict, List, Set

from app.services.evalix_screening.extractor import detect_keyword_stuffing
from app.services.evalix_screening.profile_parser import TECH_SKILLS

_TECH_SKILLS_LOWER = {s.lower() for s in TECH_SKILLS}
_SKILL_SECTION_HEADING = re.compile(
    r"^\s*(?:#+\s*)?(?:technical\s+skills|core\s+skills|skills|technologies|tech\s+stack|tools(?:\s*&\s*technologies)?|competencies)\s*:?\s*$",
    re.IGNORECASE,
)
_OTHER_SECTION_HEADING = re.compile(
    r"^\s*(?:#+\s*)?(?:work\s+experience|professional\s+experience|experience|employment(?:\s+history)?|projects|technical\s+projects|education|summary|professional\s+summary|profile|certifications|achievements)\s*:?\s*$",
    re.IGNORECASE,
)
_ACTION_OR_CONTEXT_WORDS = {
    "built", "designed", "architected", "developed", "implemented", "deployed", "scaled",
    "optimized", "tuned", "migrated", "maintained", "engineered", "integrated", "led",
    "authored", "configured", "automated", "reduced", "improved", "using", "with", "via",
    "in", "on", "for", "across", "serving", "handling", "processing",
}


def _extract_contextual_text(raw_text: str) -> str:
    """Return resume lines that represent narrative experience/project context rather than bare skill lists."""
    if not raw_text or not raw_text.strip():
        return ""

    contextual_lines: List[str] = []
    in_skills_section = False

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        if _SKILL_SECTION_HEADING.match(line):
            in_skills_section = True
            continue
        if _OTHER_SECTION_HEADING.match(line):
            in_skills_section = False
            contextual_lines.append(line)
            continue

        # Inline "Skills: Python, FastAPI, ..." line
        if re.match(r"^(?:technical\s+)?skills\s*:", line, re.IGNORECASE):
            continue

        if in_skills_section:
            continue

        # Detect bare comma/pipe/whitespace skill dumps appended without narrative context
        tokens = re.findall(r"[a-zA-Z0-9+#.-]+", line.lower())
        if tokens:
            skill_hits = sum(1 for t in tokens if t in _TECH_SKILLS_LOWER)
            has_context_verb = any(t in _ACTION_OR_CONTEXT_WORDS for t in tokens)
            comma_or_pipe_dense = (line.count(",") + line.count("|") + line.count("•")) >= max(2, len(tokens) // 3)
            if not has_context_verb and (skill_hits / len(tokens) >= 0.5 or (comma_or_pipe_dense and skill_hits >= 3)):
                continue

        contextual_lines.append(line)

    return "\n".join(contextual_lines)


def _skill_in_context(skill: str, contextual_lower: str) -> bool:
    aliases = {skill.lower()}
    alias_map = {
        "python": {"python", "python3", "python 3", "py"},
        "javascript": {"javascript", "js", "es6", "ecmascript"},
        "typescript": {"typescript", "ts"},
        "go": {"go", "golang"},
        "react": {"react", "react.js", "reactjs"},
        "next.js": {"next.js", "nextjs"},
        "node.js": {"node.js", "nodejs", "node"},
        "vue": {"vue", "vue.js", "vuejs"},
        "postgresql": {"postgresql", "postgres", "psql"},
        "mongodb": {"mongodb", "mongo"},
        "aws": {"aws", "amazon web services"},
        "gcp": {"gcp", "google cloud", "google cloud platform"},
        "azure": {"azure", "microsoft azure"},
        "kubernetes": {"kubernetes", "k8s", "kube"},
        "docker": {"docker", "containerization", "containerisation", "containers", "containerized"},
        "rails": {"rails", "ruby on rails"},
        "rest": {"rest", "restful apis", "rest api", "rest apis", "restful"},
        "ci/cd": {"ci/cd", "cicd", "continuous integration", "continuous delivery"},
    }
    aliases |= alias_map.get(skill.lower(), set())
    for a in aliases:
        pat = rf"(?<![a-zA-Z0-9_#+]){re.escape(a)}(?:\d+(?:\.\d+)*)?(?![a-zA-Z0-9_#+])"
        if re.search(pat, contextual_lower):
            return True
    return False


def calculate_skill_match(
    candidate_skills: List[str],
    required_skills: List[str],
    preferred_skills: List[str],
    candidate_raw_text: str = "",
) -> Dict[str, Any]:
    """Calculate skill overlap scores.
    Skills listed in a SKILLS section but not in experience/project bullets are reported as
    `unverified_skills` with partial credit, rather than `missing_skills` (fixes D7)."""
    from app.services.evalix_screening.profile_parser import _normalize_skill

    cand_set = {_normalize_skill(s).lower() for s in candidate_skills} | {s.lower() for s in candidate_skills}
    has_raw_text = bool(candidate_raw_text and len(candidate_raw_text.strip()) >= 40)
    contextual_lower = _extract_contextual_text(candidate_raw_text).lower() if has_raw_text else ""

    BARE_LIST_WEIGHT = 0.35

    matched_required: List[str] = []
    unverified_required: List[str] = []
    missing_required: List[str] = []
    req_weighted_sum = 0.0

    for s in required_skills:
        norm_s = _normalize_skill(s).lower()
        if s.lower() in cand_set or norm_s in cand_set:
            if not has_raw_text or _skill_in_context(s, contextual_lower) or _skill_in_context(_normalize_skill(s), contextual_lower):
                matched_required.append(s)
                req_weighted_sum += 1.0
            else:
                req_weighted_sum += BARE_LIST_WEIGHT
                unverified_required.append(s)
                matched_required.append(s)
        else:
            missing_required.append(s)

    matched_preferred: List[str] = []
    unverified_preferred: List[str] = []
    missing_preferred: List[str] = []
    pref_weighted_sum = 0.0

    for s in preferred_skills:
        norm_s = _normalize_skill(s).lower()
        if s.lower() in cand_set or norm_s in cand_set:
            if not has_raw_text or _skill_in_context(s, contextual_lower) or _skill_in_context(_normalize_skill(s), contextual_lower):
                matched_preferred.append(s)
                pref_weighted_sum += 1.0
            else:
                pref_weighted_sum += BARE_LIST_WEIGHT
                unverified_preferred.append(s)
                matched_preferred.append(s)
        else:
            missing_preferred.append(s)

    matched_all = matched_required + [s for s in matched_preferred if s not in matched_required]
    unverified_all = unverified_required + [s for s in unverified_preferred if s not in unverified_required]
    missing_all = missing_required + [s for s in missing_preferred if s not in missing_required]

    req_ratio = req_weighted_sum / max(1, len(required_skills))
    pref_ratio = pref_weighted_sum / max(1, len(preferred_skills)) if preferred_skills else 1.0

    skill_score = round((0.75 * req_ratio + 0.25 * pref_ratio) * 100)
    skill_score = max(20, min(100, skill_score))

    return {
        "skill_score": skill_score,
        "matched_skills": matched_all,
        "unverified_skills": unverified_all,
        "missing_skills": missing_all,
        "matched_required": matched_required,
        "unverified_required": unverified_required,
        "missing_required": missing_required,
        "matched_preferred": matched_preferred,
        "unverified_preferred": unverified_preferred,
        "missing_preferred": missing_preferred,
        "required_ratio": round(req_ratio * 100),
        "preferred_ratio": round(pref_ratio * 100),
    }


def calculate_experience_match(
    candidate_years: float,
    required_years: float,
) -> Dict[str, Any]:
    """Score candidate years of experience against job requirements."""
    if required_years <= 0.0:
        return {"experience_score": 100, "gap": None}

    ratio = candidate_years / required_years

    if ratio >= 1.0:
        bonus = int(min(15, (ratio - 1.0) * 10)) if ratio > 1.0 else 15
        score = min(100, 85 + bonus)
        gap = None
    elif ratio >= 0.75:
        score = 75
        gap = f"Experience ({candidate_years} yrs) slightly below requirement ({required_years} yrs)"
    elif ratio >= 0.5:
        score = 55
        gap = f"Experience ({candidate_years} yrs) below requirement ({required_years} yrs)"
    else:
        score = 35
        gap = f"Significant experience deficit ({candidate_years} yrs vs {required_years} yrs required)"

    return {
        "experience_score": score,
        "gap": gap,
    }


def calculate_education_match(
    candidate_edu_level: int,
    required_edu_level: int,
) -> Dict[str, Any]:
    """Score candidate education against required minimum education level."""
    if required_edu_level <= 0 or candidate_edu_level >= required_edu_level:
        return {"education_score": 100, "gap": None}

    diff = required_edu_level - candidate_edu_level
    if diff == 1:
        score = 75
        gap = "Education level slightly below target degree requirement"
    else:
        score = 50
        gap = "Education does not meet formal degree requirement"

    return {
        "education_score": score,
        "gap": gap,
    }


def calculate_semantic_similarity(
    candidate_text: str,
    job_text: str,
    precomputed_vector_score: float = -1.0,
) -> int:
    """Compute semantic overlap score between candidate profile and job posting."""
    if precomputed_vector_score >= 0.0:
        return max(30, min(100, round(precomputed_vector_score * 100)))

    cand_tokens = set(candidate_text.lower().split())
    job_tokens = set(job_text.lower().split()) - {"and", "the", "for", "with", "a", "in", "to", "of"}

    if not job_tokens:
        return 70

    overlap = len(cand_tokens & job_tokens)
    similarity = overlap / max(5, len(job_tokens))
    scaled = min(100, max(35, round(similarity * 120)))
    return scaled


def match_candidate_to_job(
    candidate_id: str,
    job_id: str,
    candidate_profile: Dict[str, Any],
    job_profile: Dict[str, Any],
    candidate_raw_text: str = "",
    job_raw_text: str = "",
    semantic_score_override: float = -1.0,
) -> Dict[str, Any]:
    """Run full Evalix candidate ↔ job matching algorithm."""
    cand_skills = candidate_profile.get("skills") or []
    req_skills = job_profile.get("required_skills") or []
    pref_skills = job_profile.get("preferred_skills") or []

    cand_years = float(candidate_profile.get("years_experience") or 0.0)
    req_years = float(job_profile.get("min_experience_years") or 0.0)

    cand_edu_level = candidate_profile.get("education", {}).get("level", 2)
    req_edu_level = job_profile.get("min_education_level", 2)

    # 1. Skill Match (weighted by experience/projects context)
    skill_res = calculate_skill_match(
        cand_skills, req_skills, pref_skills, candidate_raw_text=candidate_raw_text
    )

    # 2. Experience Match
    exp_res = calculate_experience_match(cand_years, req_years)

    # 3. Education Match
    edu_res = calculate_education_match(cand_edu_level, req_edu_level)

    # 4. Semantic Similarity (measured over contextual text when raw resume is provided)
    contextual_for_sem = _extract_contextual_text(candidate_raw_text) if candidate_raw_text else ""
    semantic_score = calculate_semantic_similarity(
        contextual_for_sem or candidate_raw_text or " ".join(cand_skills),
        job_raw_text or " ".join(req_skills + pref_skills),
        precomputed_vector_score=semantic_score_override,
    )

    # 5. Qualification Gaps Analysis
    qualification_gaps: List[str] = []
    if exp_res["gap"]:
        qualification_gaps.append(exp_res["gap"])
    if edu_res["gap"]:
        qualification_gaps.append(edu_res["gap"])
    for missing_crit in skill_res["missing_required"][:3]:
        qualification_gaps.append(f"Missing core required skill: {missing_crit}")
    for unver_crit in skill_res.get("unverified_required", [])[:3]:
        qualification_gaps.append(f"Unverified skill (listed but not demonstrated in experience): {unver_crit}")

    # 6. Overall Composite Score
    overall = (
        0.40 * skill_res["skill_score"]
        + 0.25 * exp_res["experience_score"]
        + 0.15 * edu_res["education_score"]
        + 0.20 * semantic_score
    )
    if candidate_raw_text:
        stuffing = detect_keyword_stuffing(candidate_raw_text)
        if stuffing.get("stuffing_detected"):
            overall *= 1.0 - stuffing.get("penalty", 0.0)

    overall_score = max(15, min(100, round(overall)))

    # Allow full 100% match when all required skills and criteria are fully satisfied
    if len(skill_res["missing_required"]) == 0 and not skill_res.get("unverified_required") and not exp_res["gap"] and not edu_res["gap"] and skill_res["skill_score"] >= 95 and semantic_score >= 90:
        overall_score = 100

    return {
        "candidate_id": candidate_id,
        "job_id": job_id,
        "overall_score": overall_score,
        "skill_score": skill_res["skill_score"],
        "experience_score": exp_res["experience_score"],
        "education_score": edu_res["education_score"],
        "semantic_score": semantic_score,
        "matched_skills": skill_res["matched_skills"],
        "unverified_skills": skill_res.get("unverified_skills", []),
        "missing_skills": skill_res["missing_skills"],
        "qualification_gaps": qualification_gaps,
        "required_match_pct": skill_res["required_ratio"],
        "preferred_match_pct": skill_res["preferred_ratio"],
    }
