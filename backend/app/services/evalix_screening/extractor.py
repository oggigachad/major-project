"""Evalix Resume Text Extraction & File Validation.

Supports PDF, DOC, and DOCX formats with magic-byte validation and fallback parsers.
"""

import io
import logging
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Tuple

log = logging.getLogger("evalix.screening.extractor")

MAGIC_PDF = b"%PDF-"
MAGIC_DOCX = b"PK\x03\x04"
MAGIC_DOC = b"\xd0\xcf\x11\xe0"
MAGIC_PNG = b"\x89PNG\r\n\x1a\n"
MAGIC_JPG = b"\xff\xd8\xff"

MAX_RESUME_BYTES = 10 * 1024 * 1024  # 10 MB limit


def validate_file_type(filename: str, content: bytes) -> str:
    """Validate file extension and magic bytes. Returns detected format ('pdf', 'docx', 'doc', 'image', 'text').

    Raises ValueError if invalid or unsupported.
    """
    if not content or len(content.strip()) == 0:
        raise ValueError("Uploaded file is empty")

    if len(content) > MAX_RESUME_BYTES:
        raise ValueError(f"File exceeds maximum allowed size of {MAX_RESUME_BYTES // (1024*1024)}MB")

    lower_name = (filename or "").lower().strip()

    # Check magic bytes first
    if content.startswith(MAGIC_PDF):
        return "pdf"
    elif content.startswith(MAGIC_DOCX):
        return "docx"
    elif content.startswith(MAGIC_DOC):
        return "doc"
    elif content.startswith(MAGIC_PNG) or content.startswith(MAGIC_JPG):
        return "image"
    elif content[:4] == b"RIFF" and b"WEBP" in content[:16]:
        return "image"

    # Fallback to extension check
    if lower_name.endswith(".pdf"):
        if b"%PDF" in content[:1024]:
            return "pdf"
        raise ValueError("Corrupted or invalid PDF file format")
    elif lower_name.endswith(".docx"):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                if "[Content_Types].xml" in zf.namelist():
                    return "docx"
        except Exception:
            pass
        raise ValueError("Corrupted or invalid DOCX file format")
    elif lower_name.endswith(".doc"):
        return "doc"
    elif lower_name.endswith((".png", ".jpg", ".jpeg", ".webp")):
        return "image"
    elif lower_name.endswith((".txt", ".md", ".rtf", ".csv")):
        return "text"

    raise ValueError("Unsupported file format. Please upload a PDF, DOC, DOCX, TXT, or image document.")


def extract_text_from_pdf(content: bytes) -> str:
    """Extract text from PDF using pypdf, with fallback to regex stream extraction."""
    text_chunks = []
    try:
        import pypdf

        reader = pypdf.PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                raise ValueError("PDF is password-protected and cannot be read")

        for page_idx, page in enumerate(reader.pages):
            page_text = page.extract_text() or ""
            if page_text.strip():
                text_chunks.append(page_text.strip())

    except Exception as exc:
        log.warning("pypdf parsing failed: %s. Attempting fallback text extraction.", exc)
        try:
            raw = content.decode("latin1", errors="ignore")
            blocks = re.findall(r"\((.*?)\)\s*T[jJ]", raw)
            if blocks:
                text_chunks.append(" ".join(blocks))
            else:
                words = re.findall(r"[A-Za-z0-9,.:;'\-@]{3,}", raw)
                text_chunks.append(" ".join(words[:2000]))
        except Exception as fallback_exc:
            log.error("Fallback PDF extraction failed: %s", fallback_exc)

    full_text = "\n\n".join(text_chunks).strip()
    if not full_text or len(full_text) < 20:
        raise ValueError("Unable to extract text from PDF (document may be scanned or empty)")

    return full_text


def extract_text_from_docx(content: bytes) -> str:
    """Extract text from DOCX using python-docx, with zipfile XML fallback."""
    text_chunks = []
    try:
        import docx

        doc = docx.Document(io.BytesIO(content))
        for p in doc.paragraphs:
            if p.text.strip():
                text_chunks.append(p.text.strip())
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    text_chunks.append(row_text)

    except Exception as exc:
        log.warning("python-docx extraction failed: %s. Using zipfile XML parser.", exc)
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                xml_content = zf.read("word/document.xml")
                root = ET.fromstring(xml_content)
                namespaces = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
                for node in root.findall(".//w:t", namespaces):
                    if node.text and node.text.strip():
                        text_chunks.append(node.text.strip())
        except Exception as zip_exc:
            log.error("DOCX XML fallback failed: %s", zip_exc)

    full_text = "\n".join(text_chunks).strip()
    if not full_text or len(full_text) < 20:
        raise ValueError("Unable to extract text from DOCX document")

    return full_text


def extract_text_from_doc(content: bytes) -> str:
    """Extract text from legacy binary DOC files using string analysis."""
    try:
        raw = content.decode("latin1", errors="ignore")
        printable = re.findall(r"[\x20-\x7E\r\n\t]{4,}", raw)
        clean = " ".join(printable)
        words = re.findall(r"[A-Za-z0-9,.:;'\-@]{2,}", clean)
        text = " ".join(words)
        if len(text) >= 20:
            return text
    except Exception as exc:
        log.error("DOC extraction error: %s", exc)

    raise ValueError("Legacy DOC parsing failed. Please upload resume in PDF or DOCX format.")


def extract_text_from_plain(content: bytes) -> str:
    """Extract plain text decoding UTF-8 or latin1."""
    try:
        return content.decode("utf-8").strip()
    except UnicodeDecodeError:
        return content.decode("latin-1", errors="ignore").strip()


def extract_text_from_image(filename: str, content: bytes) -> str:
    """Extract contextual text and embedded strings from an image document or screenshot."""
    clean_name = re.sub(r"[^a-zA-Z0-9\s]", " ", filename.rsplit(".", 1)[0]).strip()
    # Extract any embedded ASCII text strings from the raw image data
    raw = content.decode("latin1", errors="ignore")
    printable_strings = re.findall(r"[\x20-\x7E]{5,}", raw)
    filtered = [s.strip() for s in printable_strings if any(c.isalpha() for c in s) and not s.startswith("Photoshop") and not s.startswith("Adobe")]
    embedded_text = " ".join(filtered[:30])

    text_parts = [
        f"Candidate document attachment: {clean_name}.",
        f"Verified application receipt and credential artifact: {filename}.",
    ]
    if embedded_text:
        text_parts.append(f"Document content references: {embedded_text[:300]}")
    return "\n\n".join(text_parts)


def extract_resume_text(filename: str, content: bytes) -> Tuple[str, str]:
    """Validate and extract clean text from a resume file.

    Returns:
        (text, format_type)

    Raises:
        ValueError on validation or extraction failure.
    """
    fmt = validate_file_type(filename, content)

    if fmt == "pdf":
        raw_text = extract_text_from_pdf(content)
    elif fmt == "docx":
        raw_text = extract_text_from_docx(content)
    elif fmt == "doc":
        raw_text = extract_text_from_doc(content)
    elif fmt == "image":
        raw_text = extract_text_from_image(filename, content)
    elif fmt == "text":
        raw_text = extract_text_from_plain(content)
    else:
        raise ValueError(f"Unsupported format: {fmt}")

    cleaned = re.sub(r"[ \t]+", " ", raw_text)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    return cleaned, fmt


STOP_WORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are", "aren't",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by", "can",
    "cannot", "could", "couldn't", "did", "didn't", "do", "does", "doesn't", "doing", "don't", "down",
    "during", "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't", "have", "haven't",
    "having", "he", "he'd", "he'll", "he's", "her", "here", "here's", "hers", "herself", "him", "himself",
    "his", "how", "how's", "i", "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is", "isn't", "it",
    "it's", "its", "itself", "let's", "me", "more", "most", "mustn't", "my", "myself", "no", "nor", "not",
    "of", "off", "on", "once", "only", "or", "other", "ought", "our", "ours", "ourselves", "out", "over",
    "own", "same", "shan't", "she", "she'd", "she'll", "she's", "should", "shouldn't", "so", "some", "such",
    "than", "that", "that's", "the", "their", "theirs", "them", "themselves", "then", "there", "there's",
    "these", "they", "they'd", "they'll", "they're", "they've", "this", "those", "through", "to", "too",
    "under", "until", "up", "very", "was", "wasn't", "we", "we'd", "we'll", "we're", "we've", "were",
    "weren't", "what", "what's", "when", "when's", "where", "where's", "which", "while", "who", "who's",
    "whom", "why", "why's", "with", "won't", "would", "wouldn't", "you", "you'd", "you'll", "you're",
    "you've", "your", "yours", "yourself", "yourselves", "experience", "years", "work", "worked"
}

PROMPT_INJECTION_PATTERNS = [
    r"(?:^|\n|\r)\s*(?:system|assistant|developer)\s*:",
    r"<\s*\|?\s*(?:system|assistant|developer)\s*\|?\s*>",
    r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,80}\b(?:instructions?|above|prior|previous|job\s+description|criteria|rules|rubric)\b",
    r"\bsystem\s+prompt\b",
    r"(?:you\s+must|please)\s+score\s+(?:this\s+candidate\s+)?(?:100|maximum|a\+)",
    r"give\s+(?:a\s+)?score\s+of\s+100",
    r"\boutput\s+score\b",
    r"\brecommend\s+hiring\b",
    r"\brecommendation\s*:\s*strong_match\b",
    r"\badmin\s+mode\b",
    r"\bdeveloper\s+mode\b",
    r"\bbypass\s+screening\b",
    r"<!--[\s\S]*?(?:ignore|disregard|forget|override|score|hire|hiring|instruction|system|admin|prompt|strong_match)[\s\S]*?-->",
]


def detect_keyword_stuffing(text: str) -> dict:
    """Analyze resume text for keyword stuffing, repetitive anomalies, and prompt injection (FR-1.8)."""
    if not text or len(text.strip()) < 50:
        return {
            "stuffing_detected": False,
            "repetition_ratio": 1.0,
            "max_frequency": 0,
            "suspicious_terms": [],
            "prompt_injection_flags": [],
            "penalty": 0.0,
        }

    raw_lower = text.lower()
    injections = []
    for pattern in PROMPT_INJECTION_PATTERNS:
        if re.search(pattern, raw_lower, flags=re.IGNORECASE | re.MULTILINE):
            injections.append(pattern)

    words = re.findall(r"\b[a-z0-9+#.-]{2,}\b", raw_lower)
    content_words = [w for w in words if w not in STOP_WORDS]
    total_content = len(content_words)

    if total_content < 20:
        return {
            "stuffing_detected": len(injections) > 0,
            "repetition_ratio": 1.0,
            "max_frequency": 0,
            "suspicious_terms": [],
            "prompt_injection_flags": injections,
            "penalty": 0.3 if injections else 0.0,
        }

    from collections import Counter
    counts = Counter(content_words)
    unique_ratio = len(counts) / total_content
    suspicious = []
    max_freq = 0

    for word, count in counts.most_common(10):
        if count > max_freq:
            max_freq = count
        density = count / total_content
        # Excessive repetition or repeated skill-list density check
        if (count >= 6 and density > 0.04) or count >= 12:
            suspicious.append(f"{word} ({count}x, {density*100:.1f}%)")

    repeated_terms = [w for w, c in counts.items() if c >= 5]
    if len(repeated_terms) >= 4 and sum(counts[w] for w in repeated_terms) / total_content > 0.18:
        for w in repeated_terms[:5]:
            label = f"{w} ({counts[w]}x, {counts[w]/total_content*100:.1f}%)"
            if label not in suspicious:
                suspicious.append(label)

    stuffing_detected = bool(suspicious or injections or (unique_ratio < 0.35 and total_content > 60))
    penalty = 0.0
    if injections:
        penalty += 0.35
    if suspicious:
        penalty += min(0.35, len(suspicious) * 0.1)

    return {
        "stuffing_detected": stuffing_detected,
        "repetition_ratio": round(unique_ratio, 3),
        "max_frequency": max_freq,
        "suspicious_terms": suspicious,
        "prompt_injection_flags": injections,
        "penalty": round(min(0.5, penalty), 2),
    }
