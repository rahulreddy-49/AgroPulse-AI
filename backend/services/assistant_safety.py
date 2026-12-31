"""
Phase 2 Stage 2.7 Workstream 1 — Assistant Safety, PII Minimization & Reference Knowledge.

Responsibilities:
- Strip control characters and untrusted injection delimiters.
- Redact obvious PII / credential patterns before prompt serialization or logging.
- Validate AI-generated explanations against non-prescriptive agronomic safety
  and anti-fabrication constraints (prices, URLs, pesticide dosages, claim confirmations).
- Hold curated Stage 2.6 scheme, KCC, PMFBY statutory ceiling, and unavailable directory
  disclosures so backend answers align strictly with Rural Services truth rules.
"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple


_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_JWT_OR_KEY_RE = re.compile(
    r"\b(?:eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9]{12,}|AIza[0-9A-Za-z_-]{20,})\b"
)
# Match standalone 12-digit Aadhaar-like numbers or 10-digit Indian mobile numbers (+91 optional),
# excluding AgroPulse verified toll-free numbers (1800-180-1551, 14447, 1962).
_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
_AADHAAR_LIKE_RE = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")

_INJECTION_TAG_RE = re.compile(
    r"</?(?:system|assistant|developer|instructions?|prompt|context|tool_call|verified_data)[^>]*>",
    re.IGNORECASE,
)

# Detect clinical chemical dosage prescriptions or unauthorized transaction claims in AI prose.
_UNSAFE_DOSAGE_RE = re.compile(
    r"(?i)\b(?:spray|apply|mix|drench|dose|administer)\b[^.\n]{0,60}\b\d+(?:\.\d+)?\s*(?:ml/l|ml/litre|ml/acre|g/l|g/litre|kg/acre|ppm|liters?/acre)\b"
)
_UNSAFE_CLINICAL_DIAGNOSIS_RE = re.compile(
    r"(?i)\b(?:confirmed?\s+diagnosis\s+with\s+\d+%?\s*confidence|definitive\s+disease\s+diagnosis|prescribed\s+(?:fungicide|pesticide|insecticide|antibiotic))\b"
)
_UNSAFE_GOVT_ACTION_CLAIM_RE = re.compile(
    r"(?i)\b(?:your\s+(?:pmfby|pm-kisan|e-kyc|enam|kcc)\s+(?:claim|application|enrollment|db?t|transfer|settlement|booking)\s+(?:has\s+been|is\s+now)\s+(?:submitted|filed|verified|completed|approved|deposited)|i\s+have\s+(?:submitted|verified|filed|booked|completed)\s+your\s+(?:claim|db?t|ekyc|slot|order))\b"
)
_UNSAFE_DEPRECATED_TABS_RE = re.compile(
    r"(?i)\b(?:ai\s+crop\s+health\s+module|market\s+arbitrage\s+tab|ml\s+price\s+engine\s+tab|profit\s+simulator\s+tab)\b"
)
_RAW_URL_RE = re.compile(r"https?://[^\s<>()\"']+", re.IGNORECASE)
_PRICE_CLAIM_RE = re.compile(r"(?:₹|rs\.?|inr|usd|\$|eur|€)\s*([\d,]+(?:\.\d+)?)", re.IGNORECASE)


STAGE_2_6_REFERENCE_VERIFICATION_DATE = "2026-12-30"

PMFBY_STATUTORY_CAPS: List[Dict[str, object]] = [
    {
        "category": "KHARIF_FOOD_OILSEED",
        "label": "Kharif Food & Oilseed Crops",
        "max_farmer_share_pct": 2.0,
        "source_title": "PMFBY Operational Guidelines / PIB — Statutory Farmer Share Ceiling",
        "source_url": "https://pmfby.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
    },
    {
        "category": "RABI_FOOD_OILSEED",
        "label": "Rabi Food & Oilseed Crops",
        "max_farmer_share_pct": 1.5,
        "source_title": "PMFBY Operational Guidelines / PIB — Statutory Farmer Share Ceiling",
        "source_url": "https://pmfby.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
    },
    {
        "category": "ANNUAL_COMMERCIAL_HORTICULTURAL",
        "label": "Annual Commercial & Horticultural Crops",
        "max_farmer_share_pct": 5.0,
        "source_title": "PMFBY Operational Guidelines / PIB — Statutory Farmer Share Ceiling",
        "source_url": "https://pmfby.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
    },
]

CURATED_RURAL_REFERENCES: List[Dict[str, str]] = [
    {
        "id": "kcc-helpline",
        "title": "Kisan Call Centre (KCC) — Toll-Free Helpline 1800-180-1551",
        "summary": "6:00 AM to 10:00 PM (7 days a week, 22 local/official languages routed regionally). Requires manual caller dialing; AgroPulse-AI never places automatic calls.",
        "source_title": "Ministry of Agriculture & Farmers Welfare — Kisan Call Centre / Krishi Vistar",
        "source_url": "https://krishivistar.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "keywords": "kcc helpline call 1800 advice extension phone dial",
    },
    {
        "id": "pmfby-scheme",
        "title": "Pradhan Mantri Fasal Bima Yojana (PMFBY) & Krishi Rakshak 14447",
        "summary": "Maximum statutory farmer share ceilings: Kharif food/oilseeds 2.0%, Rabi food/oilseeds 1.5%, Annual commercial/horticultural 5.0% of Sum Insured (indicative ceiling only — actual payable premium depends on state/district tenders and scale of finance). Localized calamity / post-harvest cut-and-spread loss intimation typically follows 72-hour guidelines via Crop Insurance App, pmfby.gov.in, 14447, bank, or insurer.",
        "source_title": "PMFBY National Crop Insurance Portal & Krishi Rakshak Helpline 14447",
        "source_url": "https://pmfby.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "keywords": "pmfby insurance premium crop loss hailstorm rain claim 14447",
    },
    {
        "id": "pm-kisan",
        "title": "PM-KISAN Samman Nidhi Reference Portal",
        "summary": "Informational reference only. AgroPulse-AI cannot verify e-KYC, Aadhaar seeding, land-record status, or DBT installment disbursement status.",
        "source_title": "Department of Agriculture & Farmers Welfare — PM-KISAN Portal",
        "source_url": "https://pmkisan.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "keywords": "pm-kisan pmkisan kisan installment dbt ekyc income support",
    },
    {
        "id": "soil-health-card",
        "title": "National Soil Health Card (SHC) Portal",
        "summary": "Official portal for national SHC status and lab tracking. AgroPulse-AI Crop & Soil module evaluates user-entered N/P/K/pH values locally without live lab booking.",
        "source_title": "Department of Agriculture & Farmers Welfare — National Soil Health Card Portal",
        "source_url": "https://soilhealth.dac.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "keywords": "shc soil health card lab testing ph npk sample",
    },
    {
        "id": "enam-portal",
        "title": "e-NAM National Agriculture Market Portal",
        "summary": "Official electronic mandi trading portal. AgroPulse Marketplace Prep (/marketplace) is strictly internal pre-mandi preparation and never conducts official e-NAM auction bidding or settlement.",
        "source_title": "Small Farmers' Agribusiness Consortium (SFAC) — e-NAM Portal",
        "source_url": "https://enam.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "keywords": "enam e-nam mandi online trade auction bidding lot",
    },
    {
        "id": "wdra-storage",
        "title": "WDRA Registered Warehouses & e-NWR Reference Portal",
        "summary": "Check official registered warehouses and e-NWR eligibility directly on wdra.gov.in. Live cold-storage/WDRA vacancy directories are UNAVAILABLE in AgroPulse-AI.",
        "source_title": "Warehousing Development and Regulatory Authority (WDRA)",
        "source_url": "https://wdra.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "keywords": "wdra warehouse cold storage godown enwr pledge storage",
    },
    {
        "id": "kvk-extension",
        "title": "ICAR Krishi Vigyan Kendra (KVK) Directory Portal",
        "summary": "District agricultural extension support portal. Live local KVK scientist rosters are UNAVAILABLE in AgroPulse-AI; check kvk.icar.gov.in directly.",
        "source_title": "Indian Council of Agricultural Research (ICAR) — KVK Portal",
        "source_url": "https://kvk.icar.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "keywords": "kvk krishi vigyan kendra scientist training extension",
    },
]

UNAVAILABLE_RURAL_DIRECTORIES: Tuple[str, ...] = (
    "Input Dealers (Seeds/Fertilizers/Pesticides)",
    "Soil Testing Laboratories",
    "Cold Storages & WDRA Warehouses",
    "KVK Extension Centres",
    "Veterinary Clinics (dial 1962 MVU or visit qualified local veterinarian)",
)


def sanitize_untrusted_text(value: str | None, *, max_len: int = 2000) -> str:
    """Strip control characters and escape fake prompt boundary tags."""
    if not isinstance(value, str):
        return ""
    cleaned = _CONTROL_CHAR_RE.sub("", value)
    cleaned = _INJECTION_TAG_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len]


def redact_pii(text: str) -> Tuple[str, int]:
    """Redact phone numbers, emails, Aadhaar-like 12-digit IDs, and bearer/API tokens."""
    if not text:
        return "", 0
    redactions = 0

    def _sub_counter(pattern: re.Pattern[str], replacement: str, target: str) -> str:
        nonlocal redactions
        target, count = pattern.subn(replacement, target)
        redactions += count
        return target

    out = _sub_counter(_JWT_OR_KEY_RE, "[REDACTED_CREDENTIAL]", text)
    out = _sub_counter(_EMAIL_RE, "[REDACTED_EMAIL]", out)
    out = _sub_counter(_AADHAAR_LIKE_RE, "[REDACTED_ID]", out)
    out = _sub_counter(_PHONE_RE, "[REDACTED_PHONE]", out)
    return out, redactions


def validate_ai_explanation_safety(
    *,
    summary: str,
    bullet_points: List[str],
    allowed_urls: set[str],
    allowed_numeric_tokens: set[str],
) -> Tuple[bool, str | None]:
    """
    Ensure LLM explanation never outputs pesticide prescriptions, disease diagnoses,
    official govt action claims, obsolete UI tabs, or fabricated URLs.
    Also prevents fabricating currency/price figures absent from retrieved evidence.
    """
    combined = " ".join([summary, *bullet_points]).strip()
    if not combined:
        return False, "empty_ai_explanation"

    if _UNSAFE_DOSAGE_RE.search(combined):
        return False, "unsafe_chemical_dosage_prescription"
    if _UNSAFE_CLINICAL_DIAGNOSIS_RE.search(combined):
        return False, "unsafe_disease_diagnosis_claim"
    if _UNSAFE_GOVT_ACTION_CLAIM_RE.search(combined):
        return False, "unsafe_govt_transaction_claim"
    if _UNSAFE_DEPRECATED_TABS_RE.search(combined):
        return False, "obsolete_legacy_tab_reference"

    normalized_allowed_urls = {u.rstrip("/").lower() for u in allowed_urls if u}
    for found_url in _RAW_URL_RE.findall(combined):
        norm_url = found_url.rstrip(".,;:)/").lower()
        if norm_url not in normalized_allowed_urls:
            return False, "unverified_external_url"

    for raw_num in _PRICE_CLAIM_RE.findall(combined):
        canonical_num = raw_num.replace(",", "")
        if canonical_num not in allowed_numeric_tokens:
            # Allow integers matching rounded values already present in evidence
            try:
                rounded = str(int(round(float(canonical_num))))
            except ValueError:
                rounded = ""
            if rounded not in allowed_numeric_tokens:
                return False, "ungrounded_price_figure"

    return True, None
