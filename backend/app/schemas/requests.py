"""Request body schemas (pydantic v2) — validation mirrors the reference
zod schemas, including the same human-readable messages."""

import re
from typing import Any, List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

NAME_MIN = "Name must be at least 2 characters"
EMAIL_MSG = "Enter a valid email address"
PASSWORD_MIN = "Password must be at least 10 characters"
PASSWORD_LETTER = "Password must include a letter"
PASSWORD_DIGIT = "Password must include a number"
PASSWORD_COMPLEXITY = (
    "Password must be at least 10 characters and include at least 3 of: "
    "lowercase letter, uppercase letter, number, symbol"
)


def validate_strong_password(v: str) -> str:
    if not v or len(v) < 10:
        raise ValueError(PASSWORD_MIN)
    categories = (
        bool(re.search(r"[a-z]", v)),
        bool(re.search(r"[A-Z]", v)),
        bool(re.search(r"\d", v)),
        bool(re.search(r"[^A-Za-z0-9]", v)),
    )
    if sum(1 for c in categories if c) < 3:
        raise ValueError(PASSWORD_COMPLEXITY)
    return v


def _lower(v: Optional[str]) -> Optional[str]:
    return v.strip().lower() if v else v


LOCATION_DIAL_MAP = [
    (("india", "bharat", "mumbai", "delhi", "bangalore", "bengaluru", "bhopal", "pune", "hyderabad", "chennai", "kolkata", "noida", "gurgaon", "gurugram", "ahmedabad", "jaipur", "indore", "lucknow"), "+91"),
    (("united states", "usa", "u.s.", "new york", "san francisco", "california", "seattle", "austin", "boston", "chicago", "canada", "toronto", "vancouver"), "+1"),
    (("united kingdom", "uk", "england", "london", "manchester", "edinburgh"), "+44"),
    (("uae", "united arab emirates", "dubai", "abu dhabi"), "+971"),
    (("singapore",), "+65"),
    (("australia", "sydney", "melbourne", "brisbane"), "+61"),
    (("germany", "berlin", "munich", "frankfurt"), "+49"),
    (("france", "paris", "lyon"), "+33"),
    (("japan", "tokyo", "osaka"), "+81"),
    (("china", "beijing", "shanghai", "shenzhen"), "+86"),
    (("brazil", "sao paulo"), "+55"),
    (("south africa", "johannesburg", "cape town"), "+27"),
    (("netherlands", "amsterdam"), "+31"),
    (("switzerland", "zurich", "geneva"), "+41"),
    (("sweden", "stockholm"), "+46"),
    (("spain", "madrid", "barcelona"), "+34"),
    (("italy", "milan", "rome"), "+39"),
    (("south korea", "korea", "seoul"), "+82"),
    (("indonesia", "jakarta"), "+62"),
    (("malaysia", "kuala lumpur"), "+60"),
    (("philippines", "manila"), "+63"),
    (("vietnam", "hanoi", "ho chi minh"), "+84"),
    (("thailand", "bangkok"), "+66"),
    (("saudi arabia", "riyadh", "jeddah"), "+966"),
    (("qatar", "doha"), "+974"),
    (("israel", "tel aviv"), "+972"),
    (("ireland", "dublin"), "+353"),
    (("new zealand", "auckland"), "+64"),
    (("mexico", "mexico city"), "+52"),
    (("argentina", "buenos aires"), "+54"),
    (("nigeria", "lagos"), "+234"),
    (("kenya", "nairobi"), "+254"),
    (("egypt", "cairo"), "+20"),
    (("pakistan", "karachi", "lahore"), "+92"),
    (("bangladesh", "dhaka"), "+880"),
    (("sri lanka", "colombo"), "+94"),
    (("nepal", "kathmandu"), "+977"),
]


def infer_dial_code_from_location(location: Optional[str]) -> str:
    """Infer default country dial code from location text; defaults to +91 (India)."""
    if not location:
        return "+91"
    loc = location.strip().lower()
    for keywords, dial in LOCATION_DIAL_MAP:
        if any(kw in loc for kw in keywords):
            return dial
    return "+91"


def normalize_phone_number(phone: Optional[str], location: Optional[str] = None) -> Optional[str]:
    """Normalize phone number into E.164 format.
    - Assumes +91 automatically for 10-digit Indian numbers (or location-inferred country code).
    - Strictly enforces 10 digits for +91 (India) phone numbers.
    - Supports all international country codes.
    """
    if phone is None:
        return None
    raw = str(phone).strip()
    if not raw:
        return raw

    has_plus = raw.startswith("+") or raw.startswith("00")
    if raw.startswith("00"):
        raw = "+" + raw[2:]
        has_plus = True

    digits = re.sub(r"\D", "", raw)
    if not digits:
        raise ValueError("Enter a valid phone number")

    if has_plus:
        if digits.startswith("91"):
            local = digits[2:]
            if len(local) == 11 and local.startswith("0"):
                local = local[1:]
            if len(local) != 10:
                raise ValueError("Indian phone numbers (+91) must be exactly 10 digits")
            return f"+91{local}"
        if len(digits) < 7 or len(digits) > 15:
            raise ValueError("International phone number must be between 7 and 15 digits")
        return f"+{digits}"

    # No explicit '+' prefix provided — auto-detect country code
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]

    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"

    dial = infer_dial_code_from_location(location)
    if dial == "+91":
        if len(digits) != 10:
            raise ValueError("Indian phone numbers (+91) must be exactly 10 digits")
        return f"+91{digits}"

    if len(digits) == 10 and dial == "+1":
        return f"+1{digits}"

    if 7 <= len(digits) <= 12:
        return f"{dial}{digits}"
    if 11 <= len(digits) <= 15:
        return f"+{digits}"

    raise ValueError("Enter a valid 10-digit phone number or include your country code")


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=128)  # Accepts email or phone number
    password: str = Field(min_length=1, max_length=128)
    role: Optional[str] = None  # RECRUITER or CANDIDATE
    company_id: Optional[str] = None  # Required for Recruiter / Owner / Admin login
    remember: bool = True
    otp: Optional[str] = None
    totp: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def populate_totp(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if not data.get("totp"):
                if data.get("totp_code"):
                    data["totp"] = data["totp_code"]
                elif data.get("mfa_code"):
                    data["totp"] = data["mfa_code"]
        return data

    @field_validator("email", mode="before")
    @classmethod
    def norm_identifier(cls, v):
        if not v:
            return v
        s = str(v).strip()
        return s.lower() if "@" in s else s


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    full_name: Optional[str] = None
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    role: Optional[str] = "CANDIDATE"

    @model_validator(mode="before")
    @classmethod
    def populate_name(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "full_name" in data and ("name" not in data or not data.get("name")):
                data["name"] = data["full_name"]
            elif "name" in data and ("full_name" not in data or not data.get("full_name")):
                data["full_name"] = data["name"]
        return data

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, v):
        return _lower(v)

    @field_validator("name")
    @classmethod
    def norm_name(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError(NAME_MIN)
        return v

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return validate_strong_password(v)


class CandidateRegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    phone: str = Field(min_length=5, max_length=30)
    password: str = Field(min_length=10, max_length=128)
    skills: str = Field(min_length=1, max_length=500)
    experience: str = Field(min_length=1, max_length=200)
    education: str = Field(min_length=1, max_length=200)
    location: str = Field(min_length=1, max_length=150)
    profile_photo_url: Optional[str] = None
    profile_photo_key: Optional[str] = None
    resume_url: Optional[str] = None
    resume_key: Optional[str] = None

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, v):
        return _lower(v)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return validate_strong_password(v)


    @model_validator(mode="after")
    def validate_and_normalize_phone(self):
        if self.phone:
            self.phone = normalize_phone_number(self.phone, self.location)
        return self


class RecruiterRegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    phone: str = Field(min_length=5, max_length=30)
    password: str = Field(min_length=10, max_length=128)
    company_name: str = Field(min_length=2, max_length=150)
    company_id: Optional[str] = None
    designation: str = Field(min_length=2, max_length=100)
    company_description: Optional[str] = ""
    website: Optional[str] = ""
    location: Optional[str] = "Remote"
    company_logo_url: Optional[str] = None
    company_logo_key: Optional[str] = None
    company_docs_url: Optional[str] = None
    company_docs_key: Optional[str] = None

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, v):
        return _lower(v)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return validate_strong_password(v)

    @model_validator(mode="after")
    def validate_and_normalize_phone(self):
        if self.phone:
            self.phone = normalize_phone_number(self.phone, self.location)
        return self


class ShortlistIn(BaseModel):
    shortlisted: bool



class StageActionIn(BaseModel):
    action: str

    @field_validator("action")
    @classmethod
    def check_action(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in ("advance", "reject", "restore"):
            raise ValueError("Invalid action — use advance | reject | restore")
        return v


class BatchStageActionIn(BaseModel):
    slugs: List[str]
    action: str

    @field_validator("action")
    @classmethod
    def check_action(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in ("advance", "reject", "restore"):
            raise ValueError("Invalid action — use advance | reject | restore")
        return v


JOB_TYPES = ("Full-time", "Contract", "Part-time", "Internship")
JOB_STATUSES = ("draft", "open", "paused", "closed")


def _check_cutoffs(v):
    if v is None:
        return v
    out = {}
    for key in ("resume", "assessment", "interview"):
        if key in v and v[key] is not None:
            value = int(v[key])
            if not 0 <= value <= 100:
                raise ValueError("Cutoffs must be between 0 and 100")
            out[key] = value
    return out


class JobCreateIn(BaseModel):
    title: str = Field(min_length=3, max_length=80)
    dept: str = Field(default="Engineering", min_length=2, max_length=40)
    location: str = Field(default="Remote", min_length=2, max_length=60)
    type: str = Field(default="Full-time")
    company_id: Optional[str] = None
    company_name: Optional[str] = None
    description: Optional[str] = Field(default="", max_length=6000)
    required_skills: Optional[list[str]] = None
    min_experience_years: Optional[float] = Field(default=None, ge=0, le=50)
    weights: Optional[dict[str, float]] = None
    cutoffs: Optional[dict[str, int]] = None

    @model_validator(mode="before")
    @classmethod
    def normalize_job_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "department" in data and ("dept" not in data or not data.get("dept")):
                data["dept"] = data["department"]
            if not data.get("dept"):
                data["dept"] = "Engineering"
            if not data.get("location"):
                data["location"] = "Remote"
            if not data.get("type"):
                data["type"] = "Full-time"
        return data

    @field_validator("title", "dept", "location")
    @classmethod
    def strip_fields(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Value must not be empty")
        return v

    @field_validator("type")
    @classmethod
    def check_type(cls, v: str) -> str:
        v = v.strip()
        if v not in JOB_TYPES:
            raise ValueError("Invalid enum value. Expected 'Full-time' | 'Contract' | 'Part-time' | 'Internship'")
        return v

    @field_validator("cutoffs")
    @classmethod
    def check_cutoffs(cls, v):
        return _check_cutoffs(v)


class JobUpdateIn(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=80)
    dept: Optional[str] = Field(default=None, min_length=2, max_length=40)
    location: Optional[str] = Field(default=None, min_length=2, max_length=60)
    type: Optional[str] = None
    status: Optional[str] = None
    company_id: Optional[str] = None
    company_name: Optional[str] = None
    description: Optional[str] = Field(default=None, max_length=6000)
    required_skills: Optional[list[str]] = None
    min_experience_years: Optional[float] = Field(default=None, ge=0, le=50)
    weights: Optional[dict[str, float]] = None
    cutoffs: Optional[dict[str, int]] = None

    @field_validator("type")
    @classmethod
    def check_type(cls, v):
        if v is not None and v.strip() not in JOB_TYPES:
            raise ValueError("Invalid job type")
        return v.strip() if v else v

    @field_validator("status")
    @classmethod
    def check_status(cls, v):
        if v is not None and v.strip().lower() not in JOB_STATUSES:
            raise ValueError("Status must be draft, open, paused or closed")
        return v.strip().lower() if v else v

    @field_validator("cutoffs")
    @classmethod
    def check_cutoffs(cls, v):
        return _check_cutoffs(v)


class PresignIn(BaseModel):
    filename: str = Field(min_length=1, max_length=150)
    content_type: str = Field(min_length=3, max_length=100)
    folder: Optional[str] = "resumes"  # resumes | photos | logos | documents
    file_name: Optional[str] = None
    file_type: Optional[str] = None
    size_bytes: Optional[int] = None

    @model_validator(mode="before")
    @classmethod
    def normalize_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "file_name" in data and ("filename" not in data or not data.get("filename")):
                data["filename"] = data["file_name"]
            if "filename" in data and ("file_name" not in data or not data.get("file_name")):
                data["file_name"] = data["filename"]

            raw_type = data.get("file_type") or data.get("content_type")
            if raw_type:
                rt_lower = str(raw_type).strip().lower()
                if rt_lower in ("docx", "application/docx", "doc"):
                    raw_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                elif rt_lower in ("pdf", "application/pdf"):
                    raw_type = "application/pdf"
                data["content_type"] = raw_type
                data["file_type"] = raw_type
        return data

    @field_validator("filename")
    @classmethod
    def check_extension(cls, v: str) -> str:
        v = v.strip()
        # SVG is deliberately excluded: it can carry script (stored XSS).
        if not re.search(r"\.(pdf|doc|docx|png|jpg|jpeg|webp|webm|mp4)$", v, re.IGNORECASE):
            raise ValueError("Only PDF, Word documents, images (PNG, JPG, WEBP) or recordings (WEBM, MP4) are supported")
        return v

    @field_validator("content_type")
    @classmethod
    def check_mime(cls, v: str) -> str:
        base_mime = v.strip().lower().split(";")[0].strip()
        allowed = {
            "application/pdf",
            "application/msword",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "image/jpeg",
            "image/png",
            "image/webp",
            "video/webm",
            "audio/webm",
            "video/mp4",
            "application/octet-stream",
        }
        if base_mime not in allowed:
            raise ValueError("Unsupported content type")
        return base_mime


class CandidateStagePatchIn(BaseModel):
    stage: str

    @field_validator("stage")
    @classmethod
    def check_stage(cls, v: str) -> str:
        v = v.strip().lower()
        valid = {
            "applied": "SCREENING",
            "screened": "SCREENING",
            "screening": "SCREENING",
            "assessment": "ASSESSMENT",
            "interview": "INTERVIEW",
            "offer": "OFFER",
            "hired": "HIRED",
            "rejected": "REJECTED",
        }
        if v not in valid:
            raise ValueError(f"Invalid stage. Use one of {', '.join(valid.keys())}")
        return valid[v]


class StartAssessmentIn(BaseModel):
    candidate_id: Optional[str] = None
    job_id: Optional[str] = None
    assessment_id: Optional[str] = None



class CandidateCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    role: str = Field(min_length=2, max_length=80)
    job_id: Optional[str] = None
    location: Optional[str] = "Remote"
    summary: Optional[str] = ""
    source: Optional[str] = "Direct Application"
    stage: Optional[str] = "screening"
    matched: Optional[list[str]] = None
    missing: Optional[list[str]] = None



CONTACT_TOPICS = ("demo", "pricing", "support", "data_request", "other")


class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    company: Optional[str] = Field(default=None, max_length=120)
    topic: str = "other"
    message: str = Field(min_length=10, max_length=4000)
    # Honeypot — hidden from humans; bots that fill it are silently dropped.
    website: Optional[str] = Field(default=None, max_length=200)

    @field_validator("email", mode="before")
    @classmethod
    def norm_email(cls, v):
        return _lower(v)

    @field_validator("name", "company", "message", mode="before")
    @classmethod
    def strip_text(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("topic")
    @classmethod
    def check_topic(cls, v: str) -> str:
        if v not in CONTACT_TOPICS:
            raise ValueError("Choose a valid topic")
        return v


class DeleteAccountIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class ApplyIn(BaseModel):
    job_id: str = Field(min_length=1, max_length=80)
    resume_url: Optional[str] = None
    skills: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def norm_job_id(cls, data: Any) -> Any:
        if isinstance(data, dict):
            if "job_slug" in data and ("job_id" not in data or not data.get("job_id")):
                data["job_id"] = data["job_slug"]
        return data


class CandidateProfileUpdateIn(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    phone: Optional[str] = Field(None, min_length=5, max_length=30)
    location: Optional[str] = Field(None, max_length=150)
    skills: Optional[str] = Field(None, max_length=500)
    experience: Optional[str] = Field(None, max_length=500)
    education: Optional[str] = Field(None, max_length=500)
    resume_url: Optional[str] = None

    @model_validator(mode="after")
    def validate_and_normalize_phone(self):
        if self.phone:
            self.phone = normalize_phone_number(self.phone, self.location)
        return self


class SupabaseExchangeIn(BaseModel):
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    token: Optional[str] = None
    token_hash: Optional[str] = None
    code: Optional[str] = None
    otp: Optional[str] = None
    type: Optional[str] = "signup"
    email: Optional[str] = None


class EmailVerifyRequestIn(BaseModel):
    email: Optional[EmailStr] = None


class EmailVerifyConfirmIn(BaseModel):
    token: str = Field(min_length=6, max_length=128)


class SendOtpIn(BaseModel):
    email: EmailStr
    action: Optional[str] = "sign in"


class VerifyOtpIn(BaseModel):
    email: EmailStr
    otp: Optional[str] = Field(None, min_length=4, max_length=12)
    token: Optional[str] = Field(None, min_length=6, max_length=128)


class MfaVerifyIn(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class MfaDisableIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)
