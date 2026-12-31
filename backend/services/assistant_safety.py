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

# Backend-owned curated static catalog mirroring Stage 2.6 Rural Services & Kisan Suvidha rules.
# Strictly reference-only: never represents live government API verification, DBT status, or eligibility approval.
STAGE_2_6_SCHEME_IDS: Tuple[str, ...] = (
    "pm-kisan",
    "pmfby",
    "kcc-miss",
    "soil-health-card",
    "e-nam",
    "pm-kusum",
    "agriculture-infrastructure-fund",
)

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

CURATED_RURAL_REFERENCES: List[Dict[str, object]] = [
    {
        "id": "kcc-helpline",
        "scheme_id": None,
        "title": "Kisan Call Centre (KCC) — Toll-Free Helpline 1800-180-1551",
        "summary": "6:00 AM to 10:00 PM (7 days a week, 22 local/official languages routed regionally). Requires manual caller dialing; AgroPulse-AI never places automatic calls.",
        "source_title": "Ministry of Agriculture & Farmers Welfare — Kisan Call Centre / Krishi Vistar",
        "source_url": "https://krishivistar.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "eligibility_review_status": None,
        "required_documents_review_status": None,
        "eligibility_summary": "Available nationwide for farmer advisory via toll-free manual dialing (1800-180-1551).",
        "required_document_note": "No automatic call dialing or profile transmission; prepare crop/district notes manually.",
        "keywords": "kcc helpline call 1800 toll-free advisory phone dial",
    },
    {
        "id": "pm-kisan",
        "scheme_id": "pm-kisan",
        "title": "Pradhan Mantri Kisan Samman Nidhi (PM-KISAN)",
        "summary": "Central income support scheme for eligible landholding farmer families managed by the Ministry of Agriculture & Farmers Welfare. Informational reference only; no live DBT beneficiary status, installment ledger, or e-KYC lookup.",
        "source_title": "PM-KISAN Official Government Portal",
        "source_url": "https://pmkisan.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "eligibility_review_status": "NEEDS_REVIEW",
        "required_documents_review_status": "NEEDS_REVIEW",
        "eligibility_summary": "General farmer-family income support scope; detailed exclusion rules, state land-record seeding, and current installment norms must be verified on pmkisan.gov.in.",
        "required_document_note": "State land-record and e-KYC document requirements must be checked directly on pmkisan.gov.in (NEEDS_REVIEW).",
        "keywords": "pm-kisan pmkisan kisan installment dbt ekyc income support beneficiary",
    },
    {
        "id": "pmfby",
        "scheme_id": "pmfby",
        "title": "Pradhan Mantri Fasal Bima Yojana (PMFBY) & Krishi Rakshak 14447",
        "summary": "National crop insurance scheme providing subsidized risk coverage for notified crops across insured areas. Statutory farmer share ceilings: 2.0% (Kharif food/oilseeds), 1.5% (Rabi food/oilseeds), 5.0% (annual commercial/horticultural) of Sum Insured — indicative cap only, not exact payable premium. Individual localized/post-harvest loss intimation typically follows 72-hour guidelines via Crop Insurance App, pmfby.gov.in, 14447, bank, or insurer; no live policy or claim submission.",
        "source_title": "National Crop Insurance Portal (NCIP) / PIB",
        "source_url": "https://pmfby.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "eligibility_review_status": "VERIFIED",
        "required_documents_review_status": "NEEDS_REVIEW",
        "eligibility_summary": "Statutory farmer premium share capped at 2% (Kharif food/oilseeds), 1.5% (Rabi food/oilseeds), and 5% (annual commercial/horticultural); notified crops, cut-off dates, and state notifications must be verified on pmfby.gov.in.",
        "required_document_note": "State-specific tenant/sharecropper/loanee document lists vary by season notification — verify exact list on pmfby.gov.in (NEEDS_REVIEW).",
        "keywords": "pmfby insurance premium crop loss hailstorm rain claim 14447 bima",
    },
    {
        "id": "kcc-miss",
        "scheme_id": "kcc-miss",
        "title": "Kisan Credit Card (KCC) / Modified Interest Subvention Scheme",
        "summary": "Institutional agricultural credit and short-term crop/allied working-capital portal reference. Informational reference only; zero live bank credit eligibility, KCC balance, or interest-subvention tracking.",
        "source_title": "Kisan Rin Portal (fasalrin.gov.in / kisanrinportal.in)",
        "source_url": "https://fasalrin.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "eligibility_review_status": "NEEDS_REVIEW",
        "required_documents_review_status": "NEEDS_REVIEW",
        "eligibility_summary": "Covers agricultural & allied working capital credit frameworks; current interest subvention ceilings, prompt-repayment terms, and bank KYC norms must be confirmed via official bank / Kisan Rin guidelines.",
        "required_document_note": "Participating bank KYC and land/cropping documents vary by lender — verify via bank branch or fasalrin.gov.in (NEEDS_REVIEW).",
        "keywords": "kcc-miss credit card loan subvention interest fasalrin kisan rin bank",
    },
    {
        "id": "soil-health-card",
        "scheme_id": "soil-health-card",
        "title": "Soil Health Card (SHC) Scheme",
        "summary": "National soil nutrient testing and Soil Health Card generation program under the Ministry of Agriculture & Farmers Welfare. AgroPulse-AI evaluates user-entered SHC numbers locally without live lab directory or sample booking.",
        "source_title": "National Soil Health Card Portal (DAC&FW)",
        "source_url": "https://soilhealth.dac.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "eligibility_review_status": "VERIFIED",
        "required_documents_review_status": "NEEDS_REVIEW",
        "eligibility_summary": "Supports soil sample testing across India with standardized sampling guidelines (0–15 cm for field crops; 30–60 cm for deeper-rooted crops/orchards). State lab schedules and fee policies vary.",
        "required_document_note": "Soil sample labeling and plot registration requirements must be confirmed on soilhealth.dac.gov.in (NEEDS_REVIEW).",
        "keywords": "shc soil health card lab testing ph npk sample nutrient",
    },
    {
        "id": "e-nam",
        "scheme_id": "e-nam",
        "title": "National Agriculture Market (e-NAM)",
        "summary": "Pan-India electronic trading portal networking regulated APMC mandis for transparent price discovery. AgroPulse /marketplace provides internal pre-mandi preparation ONLY — zero authenticated e-NAM bidding or settlement.",
        "source_title": "SFAC / Ministry of Agriculture & Farmers Welfare — e-NAM Portal",
        "source_url": "https://enam.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "eligibility_review_status": "NEEDS_REVIEW",
        "required_documents_review_status": "NEEDS_REVIEW",
        "eligibility_summary": "Applies to integrated APMCs, registered farmers, FPOs, and licensed traders/commission agents; trader licensing and state integration rules vary.",
        "required_document_note": "APMC registration and bank settlement onboarding documents must be checked directly on enam.gov.in (NEEDS_REVIEW).",
        "keywords": "enam e-nam mandi online trade auction bidding lot apmc",
    },
    {
        "id": "pm-kusum",
        "scheme_id": "pm-kusum",
        "title": "Pradhan Mantri Kisan Urja Suraksha evam Utthaan Mahabhiyaan (PM-KUSUM)",
        "summary": "Central Ministry of New and Renewable Energy (MNRE) initiative for solar agricultural pumps and decentralized grid/off-grid solar power on farm land. Informational reference only; no live state quota or vendor empanelment lookup.",
        "source_title": "Ministry of New and Renewable Energy — PM-KUSUM Portal",
        "source_url": "https://pmkusum.mnre.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "eligibility_review_status": "NEEDS_REVIEW",
        "required_documents_review_status": "NEEDS_REVIEW",
        "eligibility_summary": "Targets solarization of irrigation pumps and farm-linked renewable generation; state-wise tender windows, subsidy splits, and pump HP norms must be checked with state nodal agencies.",
        "required_document_note": "State nodal agency (SNA) tender forms, pump capacity specs, and land documents require direct state portal verification (NEEDS_REVIEW).",
        "keywords": "pm-kusum kusum solar pump renewable irrigation mnre subsidy",
    },
    {
        "id": "agriculture-infrastructure-fund",
        "scheme_id": "agriculture-infrastructure-fund",
        "title": "Agriculture Infrastructure Fund (AIF)",
        "summary": "Medium-to-long-term debt financing facility portal for viable post-harvest management infrastructure and community farming assets. Informational reference only; no live loan sanction or DPR workflow.",
        "source_title": "Department of Agriculture & Farmers Welfare — AIF Portal",
        "source_url": "https://agriinfra.dac.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "eligibility_review_status": "NEEDS_REVIEW",
        "required_documents_review_status": "NEEDS_REVIEW",
        "eligibility_summary": "Covers eligible post-harvest and community farm infrastructure projects (such as warehouses, cold chains, primary processing); exact interest subvention caps, loan limits, and DPR rules must be checked on agriinfra.dac.gov.in.",
        "required_document_note": "Detailed Project Report (DPR) and bank lending appraisal requirements must be verified on agriinfra.dac.gov.in (NEEDS_REVIEW).",
        "keywords": "aif agriinfra infrastructure fund cold chain warehouse financing dpr loan",
    },
    {
        "id": "wdra-storage",
        "scheme_id": None,
        "title": "WDRA Registered Warehouses & e-NWR Reference Portal",
        "summary": "Check official registered warehouses and e-NWR eligibility directly on wdra.gov.in. Live cold-storage/WDRA vacancy directories are UNAVAILABLE in AgroPulse-AI.",
        "source_title": "Warehousing Development and Regulatory Authority (WDRA)",
        "source_url": "https://wdra.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "eligibility_review_status": None,
        "required_documents_review_status": None,
        "eligibility_summary": "Informational reference only; check registered warehouse accreditation on wdra.gov.in.",
        "required_document_note": "Commodity deposit and e-NWR pledge rules must be verified with WDRA-registered warehouses.",
        "keywords": "wdra godown enwr pledge cold storage accreditation",
    },
    {
        "id": "kvk-extension",
        "scheme_id": None,
        "title": "ICAR Krishi Vigyan Kendra (KVK) Directory Portal",
        "summary": "District agricultural extension support portal. Live local KVK scientist rosters are UNAVAILABLE in AgroPulse-AI; check kvk.icar.gov.in directly.",
        "source_title": "Indian Council of Agricultural Research (ICAR) — KVK Portal",
        "source_url": "https://kvk.icar.gov.in/",
        "verification_date": STAGE_2_6_REFERENCE_VERIFICATION_DATE,
        "review_status": "VERIFIED",
        "eligibility_review_status": None,
        "required_documents_review_status": None,
        "eligibility_summary": "Informational reference linking to ICAR KVK district portal.",
        "required_document_note": "Confirm local KVK extension contact details on kvk.icar.gov.in.",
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
