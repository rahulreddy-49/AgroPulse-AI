"""
P1.7 Trusted Market Data Acquisition, Identity Reconciliation & Pilot Service.

Builds on P1.6 (`GeospatialIntelligenceService`) without mutating historical market
observations (`agropulse_market.db`, `DELETE` mode, `12,427` rows) or relaxing verification rules.

Key safeguards:
- Preserves canonical `market_id` values; never auto-merges ambiguous markets.
- Validates external GeoPackage/CSV/JSON sources with SHA-256 verification and strict WGS84 checks.
- Excludes shared/centroid/out-of-state coordinates (`same_geometry != 0`, `check_state != 0`,
  or non-unique coords) from VERIFIED market-point status.
- Routes uncertain/duplicate-twin matches into `market_identity_review_queue` for human review.
- Stages clean 1:1 point matches through P1.6 dry-run -> explicit admin approval -> rollback.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
import sqlite3
import struct
from typing import Any, Dict, List, Optional, Sequence, Tuple
import uuid
import zipfile

from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.app_db import AppDatabase
from services.geospatial_intel_service import (
    EnrichmentDryRunRequest,
    EnrichmentRowInput,
    GeospatialIntelligenceService,
    haversine_km,
    normalize_market_identity_name,
    point_in_geometry,
    validate_wgs84_coordinate,
)
from services.mandi_registry import (
    normalize_district_token,
    normalize_geo_token,
    normalize_state_token,
)
from services.market_repository import get_market_db_path


BHUVAN_RELEASE_TAG = "india-agricultural-markets-2026-12"
BHUVAN_GPKG_URL = "https://github.com/yashveeeeeeer/india-geodata/releases/download/india-agricultural-markets-2026-12/mandis.gpkg.zip"
BHUVAN_GPKG_SHA256 = "6ED5E7B458CB27685E91EC274801FAF6043C43A61D1EF496F5DCB44D8F7256A0"

REVIEW_CLASSIFICATIONS = (
    "EXACT_1TO1",
    "CANDIDATE_HIGH",
    "AMBIGUOUS_TWIN",
    "CONFLICTING_ADMIN",
    "GEOMETRY_REJECTED",
    "UNMATCHED",
)
P19_RESOLUTION_STATUSES = (
    "CONFIRMED_DISTINCT",
    "CONFIRMED_DUPLICATE",
    "NEEDS_MORE_EVIDENCE",
    "GEOMETRY_RECHECK",
    "SOURCE_CONFLICT",
    "UNRESOLVED",
)
LEGACY_RESOLUTION_STATUSES = (
    "APPROVED_MATCH",
    "APPROVED_CANDIDATE",
    "REJECTED",
    "DEFERRED",
)
RESOLUTION_STATUSES = ("PENDING",) + P19_RESOLUTION_STATUSES + LEGACY_RESOLUTION_STATUSES
SETTLED_RESOLUTION_STATUSES = ("CONFIRMED_DISTINCT", "CONFIRMED_DUPLICATE", "APPROVED_MATCH")
PRIORITY_TIERS = ("HIGH", "NORMAL", "LOW")

_PLACEHOLDER_RATIONALES = {
    "test",
    "testing",
    "ok",
    "okay",
    "na",
    "n/a",
    "none",
    "null",
    "pending",
    "done",
    "approved",
    "rejected",
    "confirmed",
    "resolved",
    "tbd",
    "placeholder",
}


class ReviewConflictError(RuntimeError):
    """Raised when optimistic concurrency or coordinate/identity conflicts prevent resolution."""


DEFAULT_TRUSTED_SOURCES: Tuple[Dict[str, Any], ...] = (
    {
        "source_id": "isro_bhuvan_mandis_iom",
        "source_name": "ISRO Bhuvan Agricultural Markets (via Indian Open Maps / India Geodata 2026-12)",
        "official_url": BHUVAN_GPKG_URL,
        "data_owner": "National Remote Sensing Centre (NRSC), ISRO (compiled by Indian Open Maps / DataMeet)",
        "geographic_coverage": "India (3,327 mandis across states/UTs in EPSG:4326)",
        "available_fields": ["id (mandinew.*)", "mandi", "district", "source_state", "map_state", "check_state", "same_geometry", "geom (POINT EPSG:4326)"],
        "coordinate_precision": "FACILITY_POINT_EPSG4326",
        "last_updated_date": "2026-12-17",
        "license_name": "CC0 1.0 compilation + NRSC/ISRO Bhuvan origin terms + DataMeet CC BY 4.0 outlines",
        "commercial_use_allowed": 1,
        "attribution_required": 1,
        "update_frequency": "Periodic geospatial release snapshots",
        "matching_quality_note": "Point coordinates for facility yards; 5 check_state=1 and 621 same_geometry=1 records must be filtered/reviewed before verification.",
        "known_limitations": "NRSC direct WFS endpoint currently disabled; release snapshot carries verified SHA-256 checksum but excludes commodity prices and AGMARKNET IDs.",
        "reliability_tier": "AUTHORITATIVE_GOVERNMENT_ORIGIN",
        "requires_api_key": 0,
        "acquisition_status": "PILOT_READY",
    },
    {
        "source_id": "agmarknet_datagov_prices",
        "source_name": "data.gov.in AGMARKNET Daily & Historical Price APIs (9ef84268 / 35985678)",
        "official_url": "https://api.data.gov.in/",
        "data_owner": "Directorate of Marketing & Inspection (DMI), Ministry of Agriculture & Farmers Welfare, Govt. of India",
        "geographic_coverage": "India States/UTs, Districts, Regulated APMCs/Mandis",
        "available_fields": ["state", "district", "market", "commodity", "variety", "grade", "arrival_date", "min_price", "max_price", "modal_price"],
        "coordinate_precision": "NONE_TEXT_ONLY",
        "last_updated_date": "2026-12-18",
        "license_name": "Government Open Data License - India (GODL-India)",
        "commercial_use_allowed": 1,
        "attribution_required": 1,
        "update_frequency": "Daily official API updates",
        "matching_quality_note": "Authoritative source for market identity tuples and verified wholesale prices (12,427 observations in agropulse_market.db).",
        "known_limitations": "Native API response schemas provide State/District/Market strings only with ZERO latitude/longitude coordinates.",
        "reliability_tier": "OFFICIAL_PRIMARY_PRICE_SOURCE",
        "requires_api_key": 1,
        "acquisition_status": "ACTIVE_PRICE_ONLY",
    },
    {
        "source_id": "enam_portal_directory",
        "source_name": "e-NAM National Agriculture Market Directory",
        "official_url": "https://enam.gov.in/",
        "data_owner": "Small Farmers' Agribusiness Consortium (SFAC), Ministry of Agriculture & Farmers Welfare",
        "geographic_coverage": "India (1,600+ integrated e-NAM mandis)",
        "available_fields": ["state", "apmc_name", "mandi_code"],
        "coordinate_precision": "INDIRECT_APP_ONLY",
        "last_updated_date": "2026-12-01",
        "license_name": "Government Public Reference Portal (No public bulk coordinate download)",
        "commercial_use_allowed": None,
        "attribution_required": 1,
        "update_frequency": "Dynamic portal updates",
        "matching_quality_note": "Authoritative directory of e-NAM linked APMCs.",
        "known_limitations": "No official bulk REST/CSV download with WGS84 coordinates; coordinate locator restricted to interactive/mobile portal views.",
        "reliability_tier": "OFFICIAL_DIRECTORY_NO_BULK_GEO",
        "requires_api_key": 0,
        "acquisition_status": "DOCUMENTED_LIMITED",
    },
    {
        "source_id": "pmgsy_geosadak_datameet",
        "source_name": "PMGSY-III GeoSadak Rural Facilities (DataMeet Open Mirror)",
        "official_url": "https://github.com/datameet/pmgsy-geosadak",
        "data_owner": "Ministry of Rural Development / NRIDA, Govt. of India (mirrored by DataMeet)",
        "geographic_coverage": "India rural blocks & habitations (>700,000 rural POIs)",
        "available_fields": ["facility_category", "facility_name", "state", "district", "block", "lat", "lng"],
        "coordinate_precision": "RURAL_FACILITY_POINT",
        "last_updated_date": "2024-01-01",
        "license_name": "GODL-India / DataMeet Open Data Attribution",
        "commercial_use_allowed": 1,
        "attribution_required": 1,
        "update_frequency": "Static archive",
        "matching_quality_note": "Field-geotagged rural agro/market infrastructure; covers rural haats rather than all urban APMC yards.",
        "known_limitations": "Official geosadak-pmgsy.nic.in DNS currently unreachable; rural POI taxonomy does not isolate regulated AGMARKNET mandis cleanly without manual review.",
        "reliability_tier": "SECONDARY_GOVERNMENT_ARCHIVE",
        "requires_api_key": 0,
        "acquisition_status": "ASSESSED_SECONDARY",
    },
    {
        "source_id": "bolbhav_mandi_map",
        "source_name": "Gramhal Foundation Bolbhav Mandi & Location Hierarchy",
        "official_url": "https://github.com/Gramhal-Foundation/bolbhav-data",
        "data_owner": "Gramhal Foundation",
        "geographic_coverage": "India APMCs & District/Division hierarchy",
        "available_fields": ["mandi_name_en", "mandi_name_hi", "district_id", "district_name", "state_name", "mandi_code"],
        "coordinate_precision": "NONE_ADMIN_MAPPING_ONLY",
        "last_updated_date": "2025-01-01",
        "license_name": "Open Repository LICENSE (Gramhal Foundation)",
        "commercial_use_allowed": 1,
        "attribution_required": 1,
        "update_frequency": "Periodic repository updates",
        "matching_quality_note": "Useful Hindi/English mandi alias and district mapping taxonomy for review reconciliation.",
        "known_limitations": "Inspected CSV/mapping tables contain NO latitude/longitude columns.",
        "reliability_tier": "COMMUNITY_ALIAS_REFERENCE",
        "requires_api_key": 0,
        "acquisition_status": "ASSESSED_NO_COORDS",
    },
    {
        "source_id": "agropulse_world_seed",
        "source_name": "AgroPulse-AI worldLocations Internal Seed Reference",
        "official_url": "local://frontend/src/data/worldLocations.json",
        "data_owner": "AgroPulse-AI Project Seed Registry",
        "geographic_coverage": "93 India hubs + 34 US/BR/FR/AU/KE hubs",
        "available_fields": ["market_id", "market_name", "state", "district", "lat", "lng"],
        "coordinate_precision": "DISTRICT_CENTROID_ONLY",
        "last_updated_date": "2026-12-13",
        "license_name": "Internal Project Seed Data",
        "commercial_use_allowed": 1,
        "attribution_required": 0,
        "update_frequency": "Static baseline",
        "matching_quality_note": "Provides district-level reference anchors only.",
        "known_limitations": "Contains district centroids, NOT verified market yard coordinates; strictly classified UNVERIFIED (CENTROID_ONLY).",
        "reliability_tier": "CENTROID_REFERENCE_ONLY",
        "requires_api_key": 0,
        "acquisition_status": "BASELINE_UNVERIFIED",
    },
    {
        "source_id": "tn_agrimarketing_dir",
        "source_name": "Tamil Nadu Agricultural Marketing Board & Regulated Markets Directory",
        "official_url": "https://www.agrimark.tn.gov.in/",
        "data_owner": "Department of Agricultural Marketing & Agri Business, Govt. of Tamil Nadu",
        "geographic_coverage": "Tamil Nadu Regulated Markets (266 canonical AGMARKNET markets)",
        "available_fields": ["district", "regulated_market_name", "uzhavar_sandhai_directory"],
        "coordinate_precision": "NONE_DIRECTORY_INVESTIGATED",
        "last_updated_date": "2026-12-28",
        "license_name": "Govt. of Tamil Nadu Public Agricultural Portal",
        "commercial_use_allowed": None,
        "attribution_required": 1,
        "update_frequency": "Periodic portal directory",
        "matching_quality_note": "Investigated for 257 unmatched TN markets: Bhuvan TN layer uses regional committee/sandhai naming that diverges from AGMARKNET market tuples.",
        "known_limitations": "Public TN portal lists regulated markets and district offices without downloadable bulk WGS84 lat/lon shapefile; requires separate district/taluk reconciliation or official GIS release.",
        "reliability_tier": "OFFICIAL_DIRECTORY_NO_BULK_GEO",
        "requires_api_key": 0,
        "acquisition_status": "RESEARCHED_TN_GAP",
    },
)


def classify_source_freshness(
    *,
    last_updated_date: str,
    acquisition_status: str,
    last_successful_verification_at: Optional[str],
    now_dt: Optional[datetime] = None,
) -> str:
    """Determine honest source freshness status from publication, acquisition & verification metadata."""
    st_up = (acquisition_status or "").upper()
    if any(tok in st_up for tok in ("NO_BULK_GEO", "NO_COORDS", "RESEARCHED_TN_GAP", "DOCUMENTED_LIMITED")):
        return "UNAVAILABLE"
    if not last_updated_date:
        return "UNKNOWN"
    try:
        pub_dt = datetime.fromisoformat(f"{last_updated_date[:10]}T00:00:00+00:00")
    except ValueError:
        return "UNKNOWN"
    ref_now = now_dt or datetime.now(timezone.utc)
    age_days = (ref_now - pub_dt).days
    if last_successful_verification_at and age_days <= 45:
        return "CURRENT"
    if age_days <= 90:
        return "CURRENT" if st_up.startswith("ACTIVE") or st_up.startswith("PILOT") else "AGING"
    if age_days <= 365:
        return "AGING"
    return "STALE"


def classify_geometry_rejection_reason(note: str, ext: Optional[Dict[str, Any]] = None) -> str:
    """Classify a geometry rejection note into a deterministic audit category."""
    low = (note or "").lower()
    if "outside stored boundary polygon" in low:
        return "OUTSIDE_STORED_DISTRICT_POLYGON"
    if ext and int(ext.get("check_state") or 0) != 0:
        return "CHECK_STATE_MISMATCH"
    if "check_state=1" in low or "check_state!=0" in low:
        return "CHECK_STATE_MISMATCH"
    if "same_geometry" in low or "coord_dup" in low or (ext and (int(ext.get("same_geometry") or 0) != 0 or int(ext.get("coord_duplicate_count") or 1) > 1)):
        return "DUPLICATE_COORDS_OR_SAME_GEOMETRY"
    return "GEOMETRY_VALIDATION_FAILED"


def parse_gpkg_point_blob(blob: Optional[bytes]) -> Tuple[Optional[float], Optional[float]]:
    """Decode an OGC GeoPackage standard Point binary geometry into (lat, lng)."""
    if not blob or len(blob) < 8 or blob[:2] != b"GP":
        return None, None
    flags = blob[3]
    env_ind = (flags >> 1) & 0x07
    env_bytes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get(env_ind, 0)
    wkb = blob[8 + env_bytes :]
    if len(wkb) < 21:
        return None, None
    endian = "<" if wkb[0] == 1 else ">"
    gtype = struct.unpack(endian + "I", wkb[1:5])[0]
    if gtype != 1:
        return None, None
    x, y = struct.unpack(endian + "dd", wkb[5:21])
    return round(float(y), 6), round(float(x), 6)


def _clean_note(value: Any, max_len: int = 240) -> str:
    raw = str(value or "").strip()
    if raw and raw[0] in ("=", "+", "-", "@", "\t", "\r"):
        raise ValueError("Input rejected by spreadsheet/CSV formula-injection safety policy.")
    return html.escape(raw[:max_len], quote=True)


def _validate_reviewer_rationale(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", _clean_note(value, max_len=240)).strip()
    if len(cleaned) < 8:
        raise ValueError("Reviewer rationale is required and must contain at least 8 meaningful characters.")
    low = cleaned.lower().strip(".!?:;-_")
    if low in _PLACEHOLDER_RATIONALES or low.startswith("admin confirmed review action"):
        raise ValueError("Reviewer rationale cannot be empty or a generic placeholder string.")
    if not any(ch.isalpha() for ch in cleaned):
        raise ValueError("Reviewer rationale must contain descriptive explanation text.")
    return cleaned


# =============================================================================
# PYDANTIC SCHEMAS
# =============================================================================


class PilotRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str = Field("isro_bhuvan_mandis_iom", min_length=2, max_length=80)
    pilot_states: List[str] = Field(
        default_factory=lambda: ["Telangana", "Karnataka", "Gujarat", "Punjab"],
        min_length=1,
        max_length=25,
    )
    dataset_path: str = Field("", max_length=400)
    stage_exact_matches: bool = Field(True)

    @field_validator("pilot_states")
    @classmethod
    def norm_states(cls, vals: List[str]) -> List[str]:
        cleaned = [normalize_state_token(v).title() for v in vals if str(v or "").strip()]
        if not cleaned:
            raise ValueError("At least one valid pilot state is required.")
        return list(dict.fromkeys(cleaned))


class ReviewResolutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resolution_status: str = Field(..., min_length=3, max_length=32)
    matched_market_id: str = Field("", max_length=180)
    duplicate_market_ids: List[str] = Field(default_factory=list, max_length=25)
    notes: str = Field(..., min_length=1, max_length=240)
    evidence_refs: List[str] = Field(default_factory=list, max_length=20)
    apply_coordinates: bool = Field(True)
    expected_version: Optional[int] = Field(None, ge=1)
    idempotency_key: str = Field("", max_length=160)

    @field_validator("resolution_status")
    @classmethod
    def val_status(cls, v: str) -> str:
        s = str(v or "").strip().upper()
        if s not in P19_RESOLUTION_STATUSES and s not in LEGACY_RESOLUTION_STATUSES:
            raise ValueError("Invalid resolution_status.")
        return s

    @field_validator("matched_market_id", "idempotency_key")
    @classmethod
    def clean_txt(cls, v: str) -> str:
        return _clean_note(v, max_len=180)

    @field_validator("notes")
    @classmethod
    def val_rationale(cls, v: str) -> str:
        return _validate_reviewer_rationale(v)

    @field_validator("duplicate_market_ids", "evidence_refs")
    @classmethod
    def clean_str_list(cls, vals: List[str]) -> List[str]:
        out = [_clean_note(x, max_len=180) for x in vals if str(x or "").strip()]
        return list(dict.fromkeys(out))


class ReviewAssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assigned_to_user_id: Optional[str] = Field(None, max_length=80)
    priority_tier: Optional[str] = Field(None, max_length=16)
    expected_version: Optional[int] = Field(None, ge=1)

    @field_validator("priority_tier")
    @classmethod
    def val_prio(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        s = str(v).strip().upper()
        if s not in PRIORITY_TIERS:
            raise ValueError("priority_tier must be HIGH, NORMAL, or LOW.")
        return s


class ReviewRollbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str = Field(..., min_length=1, max_length=240)
    expected_version: Optional[int] = Field(None, ge=1)

    @field_validator("notes")
    @classmethod
    def val_rb_note(cls, v: str) -> str:
        return _validate_reviewer_rationale(v)


# =============================================================================
# TRUSTED ACQUISITION & RECONCILIATION SERVICE
# =============================================================================


class MarketAcquisitionService:
    """Manages source catalog, market identity reconciliation, review queue & India pilot runs."""

    def __init__(self, *, app_db: AppDatabase, market_db_path: Optional[Path] = None) -> None:
        self.app_db = app_db
        self.market_db_path = Path(market_db_path) if market_db_path else get_market_db_path()
        self.geo_intel = GeospatialIntelligenceService(app_db=app_db, market_db_path=self.market_db_path)

    def ensure_default_sources(self) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            for src in DEFAULT_TRUSTED_SOURCES:
                conn.execute(
                    """
                    INSERT INTO geo_source_catalog (
                        source_id, source_name, official_url, data_owner, geographic_coverage,
                        available_fields_json, coordinate_precision, last_updated_date, license_name,
                        commercial_use_allowed, attribution_required, update_frequency,
                        matching_quality_note, known_limitations, reliability_tier,
                        requires_api_key, acquisition_status, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(source_id) DO NOTHING
                    """,
                    (
                        src["source_id"],
                        src["source_name"],
                        src["official_url"],
                        src["data_owner"],
                        src["geographic_coverage"],
                        json.dumps(src["available_fields"]),
                        src["coordinate_precision"],
                        src["last_updated_date"],
                        src["license_name"],
                        src["commercial_use_allowed"],
                        src["attribution_required"],
                        src["update_frequency"],
                        src["matching_quality_note"],
                        src["known_limitations"],
                        src["reliability_tier"],
                        src["requires_api_key"],
                        src["acquisition_status"],
                        now_iso,
                    ),
                )

    def list_sources(self) -> List[Dict[str, Any]]:
        self.ensure_default_sources()
        with self.app_db.connect(write=False) as conn:
            rows = conn.execute("SELECT * FROM geo_source_catalog ORDER BY source_id ASC").fetchall()
            verif_rows = conn.execute(
                """
                SELECT source_name, COUNT(*) AS cnt, MAX(verified_at) AS latest_verified
                FROM market_coordinate_verifications
                WHERE verification_status = 'VERIFIED'
                GROUP BY source_name
                """
            ).fetchall()
            batch_rows = conn.execute(
                """
                SELECT source_name, MAX(created_at) AS latest_acq, MAX(approved_at) AS latest_approved
                FROM geo_enrichment_batches
                GROUP BY source_name
                """
            ).fetchall()
            pilot_latest = conn.execute(
                "SELECT source_id, MAX(created_at) AS latest_pilot FROM geo_pilot_runs GROUP BY source_id"
            ).fetchall()

        verif_by_src = {str(r["source_name"]): {"count": int(r["cnt"]), "latest_verified": str(r["latest_verified"] or "")} for r in verif_rows}
        batch_by_src = {str(r["source_name"]): {"latest_acq": str(r["latest_acq"] or ""), "latest_approved": str(r["latest_approved"] or "")} for r in batch_rows}
        pilot_by_src = {str(r["source_id"]): str(r["latest_pilot"] or "") for r in pilot_latest}

        out = []
        for r in rows:
            d = dict(r)
            d["available_fields"] = json.loads(d.pop("available_fields_json", "[]") or "[]")
            d["commercial_use_allowed"] = (
                bool(d["commercial_use_allowed"]) if d["commercial_use_allowed"] is not None else None
            )
            d["attribution_required"] = bool(d["attribution_required"])
            d["requires_api_key"] = bool(d["requires_api_key"])
            sname = d["source_name"]
            sid = d["source_id"]
            # Match verified counts cleanly for Bhuvan primary + batch sources
            v_info = verif_by_src.get(sname) or (
                verif_by_src.get("ISRO Bhuvan Agricultural Markets (India Geodata 2026-12)")
                if sid == "isro_bhuvan_mandis_iom"
                else None
            )
            b_info = batch_by_src.get(sname) or (
                batch_by_src.get("ISRO Bhuvan Agricultural Markets (India Geodata 2026-12)")
                if sid == "isro_bhuvan_mandis_iom"
                else None
            )
            d["source_publication_date"] = d["last_updated_date"]
            d["last_acquisition_at"] = pilot_by_src.get(sid) or (b_info["latest_acq"] if b_info else None)
            d["last_successful_verification_at"] = (
                (v_info["latest_verified"] if v_info else None)
                or (b_info["latest_approved"] if b_info and b_info["latest_approved"] else None)
            )
            d["verified_market_count"] = int(v_info["count"]) if v_info else 0
            d["freshness_status"] = classify_source_freshness(
                last_updated_date=str(d["last_updated_date"] or ""),
                acquisition_status=str(d["acquisition_status"] or ""),
                last_successful_verification_at=d["last_successful_verification_at"],
            )
            out.append(d)
        return out

    def load_bhuvan_gpkg_records(self, gpkg_path: Path) -> List[Dict[str, Any]]:
        import tempfile

        path = Path(gpkg_path).resolve()
        if not path.exists():
            raise FileNotFoundError(f"GeoPackage dataset not found: {path}")

        def _read_gpkg(actual_path: Path) -> Tuple[List[Dict[str, Any]], str]:
            conn = sqlite3.connect(f"file:{actual_path.as_posix()}?mode=ro", uri=True, timeout=15.0)
            conn.row_factory = sqlite3.Row
            try:
                tbl_row = conn.execute("SELECT table_name FROM gpkg_contents LIMIT 1").fetchone()
                tname = str(tbl_row["table_name"]) if tbl_row else "mandis"
                geom_row = conn.execute(
                    "SELECT column_name FROM gpkg_geometry_columns WHERE table_name = ?",
                    (tname,),
                ).fetchone()
                geom_col = str(geom_row["column_name"]) if geom_row else "geom"
                return [dict(r) for r in conn.execute(f"SELECT * FROM {tname}").fetchall()], geom_col
            finally:
                conn.close()

        if path.suffix.lower() == ".zip":
            with tempfile.TemporaryDirectory() as tmpdir:
                with zipfile.ZipFile(path, "r") as zf:
                    gpkgs = [n for n in zf.namelist() if n.endswith(".gpkg")]
                    if not gpkgs:
                        raise ValueError("ZIP archive does not contain a .gpkg file.")
                    zf.extract(gpkgs[0], tmpdir)
                    raw_rows, geom_col = _read_gpkg(Path(tmpdir) / gpkgs[0])
        else:
            raw_rows, geom_col = _read_gpkg(path)

        records: List[Dict[str, Any]] = []
        coord_counts: Counter[Tuple[float, float]] = Counter()
        parsed_cache: List[Tuple[Dict[str, Any], Optional[float], Optional[float]]] = []
        for r in raw_rows:
            rd = dict(r)
            lat, lng = parse_gpkg_point_blob(rd.pop(geom_col, None))
            if lat is not None and lng is not None:
                coord_counts[(round(lat, 4), round(lng, 4))] += 1
            parsed_cache.append((rd, lat, lng))

        for rd, lat, lng in parsed_cache:
            c_cnt = coord_counts[(round(lat, 4), round(lng, 4))] if lat is not None and lng is not None else 0
            records.append(
                {
                    "external_record_id": str(rd.get("id") or f"row_{rd.get('fid')}"),
                    "market_name": str(rd.get("mandi") or "").strip(),
                    "state": str(rd.get("map_state") or rd.get("source_state") or "").strip(),
                    "district": str(rd.get("district") or "").strip(),
                    "lat": lat,
                    "lng": lng,
                    "check_state": int(rd.get("check_state") or 0),
                    "same_geometry": int(rd.get("same_geometry") or 0),
                    "coord_duplicate_count": c_cnt,
                }
            )
        return records

    def run_pilot_reconciliation(
        self,
        *,
        actor_user_id: str,
        source_id: str,
        pilot_states: Sequence[str],
        external_records: Sequence[Dict[str, Any]],
        source_reference: str = BHUVAN_GPKG_URL,
        stage_exact_matches: bool = True,
    ) -> Dict[str, Any]:
        """
        Reconcile external market records against canonical India markets across pilot states.
        Stages strictly 1:1 verified-point matches via P1.6 dry-run without promoting uncertain pairs,
        and logs AMBIGUOUS_TWIN / CANDIDATE_HIGH / GEOMETRY_REJECTED / UNMATCHED items into
        `market_identity_review_queue`.
        """
        self.ensure_default_sources()
        norm_targets = [normalize_state_token(s) for s in pilot_states]
        existing_overlay = self.geo_intel._load_overlay_map()
        with self.app_db.connect(write=False) as conn:
            existing_queue_keys = {
                (str(r[0]), str(r[1]), str(r[2]))
                for r in conn.execute(
                    "SELECT source_id, external_record_id, match_classification FROM market_identity_review_queue"
                ).fetchall()
            }

        with self.geo_intel._connect_market_ro() as mconn:
            all_in = [
                dict(r)
                for r in mconn.execute(
                    "SELECT * FROM agricultural_markets WHERE country_iso2 = 'IN'"
                ).fetchall()
            ]
            poly_cache = mconn

            state_summaries: List[Dict[str, Any]] = []
            review_entries: List[Dict[str, Any]] = []
            staged_rows: List[EnrichmentRowInput] = []
            now_iso = datetime.now(timezone.utc).isoformat()

            for st_norm in norm_targets:
                mkts = [m for m in all_in if normalize_state_token(str(m["admin_level_1"] or "")) == st_norm]
                exts = [e for e in external_records if normalize_state_token(str(e.get("state") or "")) == st_norm]

                can_groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
                for m in mkts:
                    dt_m = normalize_district_token(st_norm, str(m["admin_level_2"] or ""))
                    nm_m = normalize_market_identity_name(str(m["market_name"] or ""))
                    if dt_m and nm_m:
                        can_groups[(dt_m, nm_m)].append(m)

                ext_groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
                for e in exts:
                    dt_e = normalize_district_token(st_norm, str(e.get("district") or ""))
                    nm_e = normalize_market_identity_name(str(e.get("market_name") or ""))
                    if dt_e and nm_e:
                        ext_groups[(dt_e, nm_e)].append(e)

                exact_1to1_cnt = 0
                already_verified_cnt = 0
                ambiguous_cnt = 0
                candidate_cnt = 0
                geom_rejected_cnt = 0
                unmatched_cnt = 0

                for (dt_m, nm_m), mlist in can_groups.items():
                    ehits = ext_groups.get((dt_m, nm_m), [])
                    if not ehits:
                        unmatched_cnt += len(mlist)
                        continue

                    # Preserve any canonical market already verified in overlay (idempotent non-overwrite guarantee)
                    if all(
                        (existing_overlay.get(str(m["market_id"])) or {}).get("verification_status") == "VERIFIED"
                        for m in mlist
                    ):
                        already_verified_cnt += len(mlist)
                        continue

                    # Separate clean facility points from flagged/duplicate geometry rows
                    clean_e: List[Dict[str, Any]] = []
                    rej_e: List[Dict[str, Any]] = []
                    for e in ehits:
                        try:
                            lat_v, lng_v = validate_wgs84_coordinate(e.get("lat"), e.get("lng"))
                        except ValueError:
                            rej_e.append(e)
                            continue
                        is_dup = int(e.get("same_geometry") or 0) != 0 or int(e.get("coord_duplicate_count") or 1) > 1
                        is_out = int(e.get("check_state") or 0) != 0
                        if is_dup or is_out:
                            rej_e.append(e)
                            continue
                        # Polygon check against stored boundary_geometries
                        bound_err = self.geo_intel._validate_point_against_boundaries(
                            poly_cache,
                            country_iso2="IN",
                            admin_area_id=str(mlist[0]["admin_area_id"]),
                            lat=lat_v,
                            lng=lng_v,
                        )
                        if bound_err:
                            rej_e.append({**e, "_bound_err": bound_err})
                            continue
                        clean_e.append({**e, "_lat": lat_v, "_lng": lng_v})

                    if not clean_e:
                        geom_rejected_cnt += len(mlist)
                        first_rej = rej_e[0]
                        raw_note = first_rej.get("_bound_err") or (
                            f"Rejected: check_state={first_rej.get('check_state')}, same_geometry={first_rej.get('same_geometry')}, coord_dup={first_rej.get('coord_duplicate_count')}"
                        )
                        qkey = (source_id, str(first_rej.get("external_record_id") or ""), "GEOMETRY_REJECTED")
                        if qkey not in existing_queue_keys:
                            existing_queue_keys.add(qkey)
                            review_entries.append(
                                self._make_review_row(
                                    source_id=source_id,
                                    ext=first_rej,
                                    classification="GEOMETRY_REJECTED",
                                    matched_id="",
                                    candidate_ids=[m["market_id"] for m in mlist],
                                    note=raw_note,
                                    pilot_state=st_norm.title(),
                                    now_iso=now_iso,
                                )
                            )
                        continue

                    if len(mlist) == 1 and len(clean_e) == 1:
                        # Clean strict 1:1 bijective match + verified WGS84 facility coordinate
                        cm = mlist[0]
                        mid = str(cm["market_id"])
                        if (existing_overlay.get(mid) or {}).get("verification_status") == "VERIFIED":
                            already_verified_cnt += 1
                            continue
                        ex = clean_e[0]
                        exact_1to1_cnt += 1
                        staged_rows.append(
                            EnrichmentRowInput(
                                market_id=mid,
                                market_name=str(cm["market_name"]),
                                state=str(cm["admin_level_1"]),
                                district=str(cm["admin_level_2"]),
                                country_iso2="IN",
                                lat=ex["_lat"],
                                lng=ex["_lng"],
                                coordinate_granularity="market_point",
                                proposed_status="VERIFIED",
                                source_reference=f"{source_reference}#{ex['external_record_id']}",
                                confidence_classification="HIGH_AUTHORITATIVE",
                                notes=f"1:1 Bhuvan facility match ({ex['external_record_id']})",
                            )
                        )
                    else:
                        # Multiple canonical siblings (e.g. Babra vs Babra APMC) or multiple clean points -> NEVER auto-merge!
                        ambiguous_cnt += len(mlist)
                        ex0 = clean_e[0]
                        cls_lbl = "AMBIGUOUS_TWIN" if len(mlist) > 1 else "CANDIDATE_HIGH"
                        qkey = (source_id, str(ex0.get("external_record_id") or ""), cls_lbl)
                        if qkey not in existing_queue_keys:
                            existing_queue_keys.add(qkey)
                            review_entries.append(
                                self._make_review_row(
                                    source_id=source_id,
                                    ext=ex0,
                                    classification=cls_lbl,
                                    matched_id="",
                                    candidate_ids=[str(m["market_id"]) for m in mlist],
                                    note=f"{len(mlist)} canonical market(s) matched {len(clean_e)} external point(s) on normalized name '{nm_m}'. Manual disambiguation required.",
                                    pilot_state=st_norm.title(),
                                    now_iso=now_iso,
                                )
                            )

                state_summaries.append(
                    {
                        "state": st_norm.title(),
                        "total_canonical_markets": len(mkts),
                        "external_source_records": len(exts),
                        "exact_1to1_matches": exact_1to1_cnt,
                        "already_verified_preserved": already_verified_cnt,
                        "ambiguous_twin_holds": ambiguous_cnt,
                        "candidate_matches": candidate_cnt,
                        "geometry_rejected": geom_rejected_cnt,
                        "unmatched_canonical": unmatched_cnt,
                    }
                )

        batch_id = ""
        batch_result = None
        if stage_exact_matches and staged_rows:
            dry_req = EnrichmentDryRunRequest(
                source_name="ISRO Bhuvan Agricultural Markets (India Geodata 2026-12)",
                source_reference=source_reference,
                verification_method="BHUVAN_FACILITY_1TO1_RECONCILIATION",
                notes=f"Controlled India acquisition ({', '.join(s['state'] for s in state_summaries)})",
                rows=staged_rows,
            )
            batch_result = self.geo_intel.stage_dry_run_batch(actor_user_id=actor_user_id, req=dry_req)
            batch_id = str(batch_result["id"])

        pilot_id = f"pilot_{uuid.uuid4().hex[:14]}"
        summary = {
            "pilot_id": pilot_id,
            "source_id": source_id,
            "states": state_summaries,
            "totals": {
                "canonical_markets": sum(s["total_canonical_markets"] for s in state_summaries),
                "external_source_records": sum(s["external_source_records"] for s in state_summaries),
                "exact_1to1_staged": sum(s["exact_1to1_matches"] for s in state_summaries),
                "already_verified_preserved": sum(s["already_verified_preserved"] for s in state_summaries),
                "ambiguous_held_for_review": sum(s["ambiguous_twin_holds"] for s in state_summaries),
                "geometry_rejected": sum(s["geometry_rejected"] for s in state_summaries),
                "unmatched_canonical": sum(s["unmatched_canonical"] for s in state_summaries),
            },
            "staged_batch_id": batch_id,
            "staged_batch_status": batch_result["status"] if batch_result else "NONE",
            "review_items_created": len(review_entries),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            for rv in review_entries:
                conn.execute(
                    """
                    INSERT INTO market_identity_review_queue (
                        id, source_id, external_record_id, external_market_name, external_state,
                        external_district, external_lat, external_lng, match_classification,
                        matched_market_id, candidate_market_ids_json, resolution_status,
                        resolution_note, pilot_state, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, ?, ?)
                    """,
                    (
                        rv["id"],
                        rv["source_id"],
                        rv["external_record_id"],
                        rv["external_market_name"],
                        rv["external_state"],
                        rv["external_district"],
                        rv["external_lat"],
                        rv["external_lng"],
                        rv["match_classification"],
                        rv["matched_market_id"],
                        json.dumps(rv["candidate_market_ids"]),
                        rv["resolution_note"],
                        rv["pilot_state"],
                        rv["created_at"],
                    ),
                )
            conn.execute(
                """
                INSERT INTO geo_pilot_runs (
                    id, source_id, pilot_states_json, summary_json, batch_id, status, actor_user_id, created_at
                ) VALUES (?, ?, ?, ?, ?, 'COMPLETED', ?, ?)
                """,
                (
                    pilot_id,
                    source_id,
                    json.dumps([s["state"] for s in state_summaries]),
                    json.dumps(summary),
                    batch_id,
                    actor_user_id,
                    summary["created_at"],
                ),
            )
            conn.execute(
                "UPDATE geo_source_catalog SET acquisition_status = 'PILOT_STAGED', updated_at = ? WHERE source_id = ?",
                (summary["created_at"], source_id),
            )
        return summary

    def _make_review_row(
        self,
        *,
        source_id: str,
        ext: Dict[str, Any],
        classification: str,
        matched_id: str,
        candidate_ids: List[str],
        note: str,
        pilot_state: str,
        now_iso: str,
    ) -> Dict[str, Any]:
        return {
            "id": f"rev_{uuid.uuid4().hex[:14]}",
            "source_id": source_id,
            "external_record_id": str(ext.get("external_record_id") or ""),
            "external_market_name": str(ext.get("market_name") or ""),
            "external_state": str(ext.get("state") or ""),
            "external_district": str(ext.get("district") or ""),
            "external_lat": ext.get("lat"),
            "external_lng": ext.get("lng"),
            "match_classification": classification,
            "matched_market_id": matched_id,
            "candidate_market_ids": candidate_ids,
            "resolution_note": note[:300],
            "pilot_state": pilot_state,
            "created_at": now_iso,
        }

    def _deserialize_queue_row(self, row: Any) -> Dict[str, Any]:
        d = dict(row)
        d["candidate_market_ids"] = json.loads(d.pop("candidate_market_ids_json", "[]") or "[]")
        d["duplicate_group_ids"] = json.loads(d.pop("duplicate_group_ids_json", "[]") or "[]")
        d["affected_canonical_count"] = len(d["candidate_market_ids"])
        cat = d.get("rejection_category") or (
            classify_geometry_rejection_reason(d.get("resolution_note") or "")
            if d.get("match_classification") == "GEOMETRY_REJECTED"
            else None
        )
        d["rejection_category"] = cat or None
        d["version"] = int(d.get("version") or 1)
        return d

    def list_review_queue(
        self,
        *,
        resolution_status: Optional[str] = None,
        match_classification: Optional[str] = None,
        pilot_state: Optional[str] = None,
        pilot_district: Optional[str] = None,
        search: Optional[str] = None,
        rejection_category: Optional[str] = None,
        assigned_to_user_id: Optional[str] = None,
        priority_tier: Optional[str] = None,
        sort_by: str = "created_desc",
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        clauses = ["1=1"]
        params: List[Any] = []
        if resolution_status:
            st_u = resolution_status.strip().upper()
            if st_u == "OPEN_BACKLOG":
                clauses.append("q.resolution_status IN ('PENDING', 'NEEDS_MORE_EVIDENCE', 'GEOMETRY_RECHECK', 'SOURCE_CONFLICT')")
            else:
                clauses.append("q.resolution_status = ?")
                params.append(st_u)
        if match_classification:
            clauses.append("q.match_classification = ?")
            params.append(match_classification.strip().upper())
        if pilot_state:
            clauses.append("(LOWER(q.pilot_state) = ? OR LOWER(q.external_state) = ?)")
            ps_l = pilot_state.strip().lower()
            params.extend([ps_l, ps_l])
        if pilot_district:
            clauses.append("LOWER(q.external_district) LIKE ?")
            params.append(f"%{pilot_district.strip().lower()}%")
        if assigned_to_user_id:
            if assigned_to_user_id.strip().upper() == "UNASSIGNED":
                clauses.append("(q.assigned_to_user_id IS NULL OR q.assigned_to_user_id = '')")
            else:
                clauses.append("q.assigned_to_user_id = ?")
                params.append(assigned_to_user_id.strip())
        if priority_tier:
            clauses.append("q.priority_tier = ?")
            params.append(priority_tier.strip().upper())
        if search:
            clauses.append(
                "(LOWER(q.external_market_name) LIKE ? OR LOWER(q.external_district) LIKE ? OR LOWER(q.candidate_market_ids_json) LIKE ? OR LOWER(q.resolution_note) LIKE ? OR LOWER(q.id) LIKE ?)"
            )
            q_like = f"%{search.strip().lower()}%"
            params.extend([q_like, q_like, q_like, q_like, q_like])
        where = " AND ".join(clauses)
        order_map = {
            "created_desc": "q.created_at DESC, q.id ASC",
            "age_asc": "q.created_at ASC, q.id ASC",
            "state_asc": "q.pilot_state ASC, q.external_district ASC, q.external_market_name ASC",
            "priority_desc": "CASE q.priority_tier WHEN 'HIGH' THEN 1 WHEN 'NORMAL' THEN 2 ELSE 3 END ASC, q.created_at ASC",
        }
        order_sql = order_map.get(sort_by, order_map["created_desc"])
        with self.app_db.connect(write=False) as conn:
            all_matching = conn.execute(
                f"""
                SELECT q.*, COALESCE(u.email, '') AS assigned_to_email, COALESCE(u.display_name, '') AS assigned_to_name
                FROM market_identity_review_queue q
                LEFT JOIN users u ON u.id = q.assigned_to_user_id
                WHERE {where}
                ORDER BY {order_sql}
                """,
                params,
            ).fetchall()
            counts_cls = {
                str(r[0]): int(r[1])
                for r in conn.execute(
                    "SELECT match_classification, COUNT(*) FROM market_identity_review_queue GROUP BY match_classification"
                ).fetchall()
            }
            counts_res = {
                str(r[0]): int(r[1])
                for r in conn.execute(
                    "SELECT resolution_status, COUNT(*) FROM market_identity_review_queue GROUP BY resolution_status"
                ).fetchall()
            }
            states_list = [
                str(r[0])
                for r in conn.execute(
                    "SELECT DISTINCT pilot_state FROM market_identity_review_queue WHERE pilot_state != '' ORDER BY pilot_state ASC"
                ).fetchall()
            ]
        enriched = []
        rej_cat_u = rejection_category.strip().upper() if rejection_category else ""
        for r in all_matching:
            d = self._deserialize_queue_row(r)
            if rej_cat_u and d.get("rejection_category") != rej_cat_u:
                continue
            enriched.append(d)
        if sort_by == "candidates_desc":
            enriched.sort(key=lambda item: (-int(item.get("affected_canonical_count") or 0), item.get("external_market_name") or ""))
        total = len(enriched)
        return {
            "total": int(total),
            "limit": limit,
            "offset": offset,
            "available_states": states_list,
            "counts_by_classification": counts_cls,
            "counts_by_resolution": counts_res,
            "items": enriched[offset : offset + limit],
        }

    def get_review_item_context(self, review_id: str) -> Dict[str, Any]:
        """Return full identity comparison, polygon geometry containment, duplicate collisions & resolution history."""
        with self.app_db.connect(write=False) as conn:
            row = conn.execute(
                """
                SELECT q.*, COALESCE(u.email, '') AS assigned_to_email, COALESCE(u.display_name, '') AS assigned_to_name
                FROM market_identity_review_queue q
                LEFT JOIN users u ON u.id = q.assigned_to_user_id
                WHERE q.id = ?
                """,
                (review_id,),
            ).fetchone()
            if row is None:
                raise LookupError(f"Review queue item '{review_id}' not found.")
            item = self._deserialize_queue_row(row)
            overlay_map = self.geo_intel._load_overlay_map_in_conn(conn)
            src_row = conn.execute("SELECT * FROM geo_source_catalog WHERE source_id = ?", (item["source_id"],)).fetchone()
            source_meta = dict(src_row) if src_row else {"source_id": item["source_id"]}
            if isinstance(source_meta.get("available_fields_json"), str):
                source_meta["available_fields"] = json.loads(source_meta.pop("available_fields_json") or "[]")

            # Sibling queue entries sharing external coordinates (<= 10m) or external record
            sibling_queue: List[Dict[str, Any]] = []
            if item.get("external_lat") is not None and item.get("external_lng") is not None:
                same_state_q = conn.execute(
                    """
                    SELECT id, external_record_id, external_market_name, external_state, external_district,
                           external_lat, external_lng, match_classification, resolution_status, matched_market_id
                    FROM market_identity_review_queue
                    WHERE id != ? AND external_lat IS NOT NULL AND external_lng IS NOT NULL
                      AND ABS(external_lat - ?) < 0.05 AND ABS(external_lng - ?) < 0.05
                    """,
                    (review_id, float(item["external_lat"]), float(item["external_lng"])),
                ).fetchall()
                for sr in same_state_q:
                    dist_m = haversine_km(float(item["external_lat"]), float(item["external_lng"]), float(sr["external_lat"]), float(sr["external_lng"])) * 1000.0
                    if dist_m <= 2000.0:
                        sd = dict(sr)
                        sd["distance_m"] = round(dist_m, 1)
                        sibling_queue.append(sd)

            dup_links = [
                dict(dr)
                for dr in conn.execute(
                    "SELECT * FROM market_identity_duplicate_links WHERE review_id = ? ORDER BY created_at DESC",
                    (review_id,),
                ).fetchall()
            ]
            history = [
                {
                    **dict(hr),
                    "duplicate_market_ids": json.loads(hr["duplicate_market_ids_json"] or "[]"),
                    "evidence_refs": json.loads(hr["evidence_refs_json"] or "[]"),
                }
                for hr in conn.execute(
                    """
                    SELECT r.*, COALESCE(u.email, '') AS actor_email, COALESCE(u.display_name, '') AS actor_name
                    FROM market_identity_review_resolutions r
                    LEFT JOIN users u ON u.id = r.actor_user_id
                    WHERE r.review_id = ?
                    ORDER BY r.created_at DESC
                    """,
                    (review_id,),
                ).fetchall()
            ]
            for h in history:
                h.pop("duplicate_market_ids_json", None)
                h.pop("evidence_refs_json", None)

        ext_lat = item.get("external_lat")
        ext_lng = item.get("external_lng")
        cand_ids: List[str] = list(item.get("candidate_market_ids") or [])
        candidates: List[Dict[str, Any]] = []
        nearby_markets: List[Dict[str, Any]] = []
        geometry_checks: List[Dict[str, Any]] = []
        boundary_features: List[Dict[str, Any]] = []
        seen_poly_ids: set[str] = set()

        with self.geo_intel._connect_market_ro() as mconn:
            for cid in cand_ids:
                raw_m = mconn.execute("SELECT * FROM agricultural_markets WHERE market_id = ?", (cid,)).fetchone()
                if raw_m is None:
                    continue
                md = dict(raw_m)
                obs = mconn.execute(
                    """
                    SELECT COUNT(*) AS obs_count, MAX(arrival_date) AS latest_observed_at,
                           (SELECT commodity FROM market_observations WHERE canonical_market_id = ? ORDER BY arrival_date DESC LIMIT 1) AS latest_commodity,
                           (SELECT modal_price FROM market_observations WHERE canonical_market_id = ? ORDER BY arrival_date DESC LIMIT 1) AS latest_modal_price
                    FROM market_observations WHERE canonical_market_id = ?
                    """,
                    (cid, cid, cid),
                ).fetchone()
                classified = self.geo_intel._classify_market_row(
                    md,
                    overlay_map.get(cid),
                    latest_obs=dict(obs) if obs else None,
                )
                dist_km = None
                if ext_lat is not None and ext_lng is not None and classified.get("lat") is not None and classified.get("lng") is not None:
                    dist_km = round(haversine_km(float(ext_lat), float(ext_lng), float(classified["lat"]), float(classified["lng"])), 3)
                classified["distance_to_external_km"] = dist_km
                classified["canonical_state"] = md.get("admin_level_1") or ""
                classified["canonical_district"] = md.get("admin_level_2") or ""
                classified["normalized_name"] = normalize_market_identity_name(str(md.get("market_name") or ""))
                classified["observation_count"] = int(obs["obs_count"]) if obs else 0
                classified["latest_commodity"] = obs["latest_commodity"] if obs else None
                classified["latest_modal_price"] = float(obs["latest_modal_price"]) if (obs and obs["latest_modal_price"] is not None) else None
                classified["latest_observed_at"] = obs["latest_observed_at"] if obs else None
                candidates.append(classified)

                # District / State Polygon containment inspection
                admin_area_id = str(md.get("admin_area_id") or "")
                poly_rows = mconn.execute(
                    """
                    SELECT bg.geom_id, bg.area_id, bg.adm_level, bg.feature_name, bg.bbox_json,
                           bg.centroid_lat, bg.centroid_lng, bg.geojson_geometry
                    FROM admin_areas aa
                    JOIN boundary_geometries bg ON bg.area_id = aa.area_id OR bg.area_id = aa.parent_area_id
                    WHERE aa.area_id = ? AND bg.is_valid = 1 AND bg.geojson_geometry IS NOT NULL
                    ORDER BY bg.adm_level DESC
                    """,
                    (admin_area_id,),
                ).fetchall()
                for pr in poly_rows:
                    gid = str(pr["geom_id"])
                    try:
                        geom_obj = json.loads(pr["geojson_geometry"])
                        bbox_obj = json.loads(pr["bbox_json"]) if pr["bbox_json"] else None
                    except (TypeError, json.JSONDecodeError):
                        continue
                    inside = (
                        bool(point_in_geometry(float(ext_lng), float(ext_lat), geom_obj, bbox=bbox_obj))
                        if (ext_lat is not None and ext_lng is not None)
                        else False
                    )
                    dist_centroid_km = (
                        round(haversine_km(float(ext_lat), float(ext_lng), float(pr["centroid_lat"]), float(pr["centroid_lng"])), 3)
                        if (ext_lat is not None and ext_lng is not None and pr["centroid_lat"] is not None and pr["centroid_lng"] is not None)
                        else None
                    )
                    geometry_checks.append(
                        {
                            "market_id": cid,
                            "geometry_id": gid,
                            "area_id": str(pr["area_id"]),
                            "adm_level": str(pr["adm_level"]),
                            "feature_name": str(pr["feature_name"] or ""),
                            "external_point_inside": inside,
                            "distance_to_boundary_centroid_km": dist_centroid_km,
                        }
                    )
                    if gid not in seen_poly_ids:
                        seen_poly_ids.add(gid)
                        boundary_features.append(
                            {
                                "type": "Feature",
                                "properties": {
                                    "geometry_id": gid,
                                    "area_id": str(pr["area_id"]),
                                    "adm_level": str(pr["adm_level"]),
                                    "feature_name": str(pr["feature_name"] or ""),
                                    "external_point_inside": inside,
                                },
                                "geometry": geom_obj,
                            }
                        )

            # Nearby verified/centroid canonical markets within 5 km of external coordinate
            if ext_lat is not None and ext_lng is not None:
                all_base = mconn.execute("SELECT market_id, market_name, country_iso2, admin_level_1, admin_level_2, lat, lng FROM agricultural_markets").fetchall()
                for bm in all_base:
                    mid_b = str(bm["market_id"])
                    ov = overlay_map.get(mid_b)
                    blat = ov["lat"] if (ov and ov.get("lat") is not None) else bm["lat"]
                    blng = ov["lng"] if (ov and ov.get("lng") is not None) else bm["lng"]
                    if blat is None or blng is None:
                        continue
                    dkm = haversine_km(float(ext_lat), float(ext_lng), float(blat), float(blng))
                    if dkm <= 5.0 and mid_b not in cand_ids:
                        nearby_markets.append(
                            {
                                "market_id": mid_b,
                                "market_name": str(bm["market_name"]),
                                "state": str(bm["admin_level_1"] or ""),
                                "district": str(bm["admin_level_2"] or ""),
                                "verification_status": ov["verification_status"] if ov else "UNVERIFIED",
                                "distance_km": round(dkm, 3),
                                "lat": float(blat),
                                "lng": float(blng),
                            }
                        )
                nearby_markets.sort(key=lambda x: x["distance_km"])

        return {
            "review_item": item,
            "external_source": source_meta,
            "candidates": candidates,
            "duplicate_investigation": {
                "sibling_queue_items": sibling_queue,
                "active_duplicate_links": dup_links,
                "nearby_canonical_within_5km": nearby_markets[:15],
            },
            "geometry_investigation": {
                "rejection_category": item.get("rejection_category"),
                "containment_checks": geometry_checks,
                "boundary_geojson": {
                    "type": "FeatureCollection",
                    "features": boundary_features[:4],
                },
            },
            "resolution_history": history,
        }

    def assign_review_item(
        self,
        review_id: str,
        *,
        admin_user_id: str,
        req: ReviewAssignmentRequest,
    ) -> Dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            row = conn.execute("SELECT * FROM market_identity_review_queue WHERE id = ?", (review_id,)).fetchone()
            if row is None:
                raise LookupError(f"Review queue item '{review_id}' not found.")
            cur_ver = int(row["version"] or 1)
            if req.expected_version is not None and cur_ver != req.expected_version:
                raise ReviewConflictError(
                    f"Version conflict on review item '{review_id}': expected v{req.expected_version}, found v{cur_ver}."
                )
            assignee = (req.assigned_to_user_id or "").strip() or None
            if assignee is not None:
                u = conn.execute("SELECT id, account_status FROM users WHERE id = ?", (assignee,)).fetchone()
                if u is None or str(u["account_status"]).upper() != "ACTIVE":
                    raise ValueError(f"Assigned reviewer user '{assignee}' was not found or is inactive.")
            new_prio = req.priority_tier or str(row["priority_tier"] or "NORMAL")
            conn.execute(
                """
                UPDATE market_identity_review_queue
                SET assigned_to_user_id = ?,
                    assigned_at = ?,
                    priority_tier = ?,
                    version = version + 1,
                    updated_at = ?
                WHERE id = ?
                """,
                (assignee, now_iso if assignee else None, new_prio, now_iso, review_id),
            )
            updated = conn.execute(
                """
                SELECT q.*, COALESCE(u.email, '') AS assigned_to_email, COALESCE(u.display_name, '') AS assigned_to_name
                FROM market_identity_review_queue q
                LEFT JOIN users u ON u.id = q.assigned_to_user_id
                WHERE q.id = ?
                """,
                (review_id,),
            ).fetchone()
        return self._deserialize_queue_row(updated)

    def resolve_review_item(
        self,
        review_id: str,
        *,
        admin_user_id: str,
        req: ReviewResolutionRequest,
        _fail_after_step: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Atomically execute human market-identity resolution inside ONE serialized transaction
        spanning the operation journal, optional enrichment verification batch, duplicate
        relationship links, pre/post resolution history snapshot, and queue status transition.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        op_id = f"revop_{uuid.uuid4().hex[:14]}"
        res_id = f"revres_{uuid.uuid4().hex[:14]}"
        status_u = req.resolution_status.upper()

        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            if req.idempotency_key:
                prev_op = conn.execute(
                    "SELECT * FROM market_identity_review_operations WHERE review_id = ? AND idempotency_key = ?",
                    (review_id, req.idempotency_key),
                ).fetchone()
                if prev_op is not None:
                    if str(prev_op["status"]) == "COMPLETED":
                        cur_row = conn.execute("SELECT * FROM market_identity_review_queue WHERE id = ?", (review_id,)).fetchone()
                        res_d = self._deserialize_queue_row(cur_row)
                        res_d["applied_batch_id"] = str(prev_op["linked_batch_id"] or "")
                        res_d["operation_id"] = str(prev_op["op_id"])
                        res_d["idempotent_replay"] = True
                        return res_d
                    raise ReviewConflictError(f"Operation with idempotency_key '{req.idempotency_key}' already exists in status '{prev_op['status']}'.")

            row = conn.execute("SELECT * FROM market_identity_review_queue WHERE id = ?", (review_id,)).fetchone()
            if row is None:
                raise LookupError(f"Review queue item '{review_id}' not found.")
            row_d = self._deserialize_queue_row(row)
            ver_before = int(row_d["version"])
            if req.expected_version is not None and ver_before != req.expected_version:
                raise ReviewConflictError(
                    f"Concurrent modification detected on '{review_id}': expected v{req.expected_version}, actual v{ver_before}."
                )
            prev_status = str(row_d["resolution_status"])
            if prev_status in SETTLED_RESOLUTION_STATUSES:
                raise ReviewConflictError(
                    f"Review item '{review_id}' is already settled as '{prev_status}'. Execute rollback before re-resolving."
                )

            cand_ids: List[str] = list(row_d["candidate_market_ids"])
            target_id = req.matched_market_id.strip()
            dup_ids: List[str] = [d for d in req.duplicate_market_ids if d]
            requires_target = status_u in ("CONFIRMED_DISTINCT", "CONFIRMED_DUPLICATE", "APPROVED_MATCH", "APPROVED_CANDIDATE")
            if requires_target and not target_id:
                raise ValueError(f"matched_market_id is required when resolving as '{status_u}'.")

            mkt_country = ""
            mkt_state = ""
            base_mkt: Optional[Dict[str, Any]] = None
            with self.geo_intel._connect_market_ro() as mconn:
                if target_id:
                    mr = mconn.execute("SELECT * FROM agricultural_markets WHERE market_id = ?", (target_id,)).fetchone()
                    if mr is None:
                        raise ValueError(f"Canonical market_id '{target_id}' does not exist in canonical registry.")
                    base_mkt = dict(mr)
                    if cand_ids and target_id not in cand_ids:
                        raise ValueError(
                            f"Canonical market_id '{target_id}' does not belong to candidate set for '{review_id}'."
                        )
                    mkt_country = str(base_mkt.get("country_iso2") or "").upper()
                    mkt_state = str(base_mkt.get("admin_level_1") or "")
                    ext_state_norm = normalize_state_token(str(row_d.get("external_state") or ""))
                    canon_state_norm = normalize_state_token(mkt_state)
                    if ext_state_norm and canon_state_norm and ext_state_norm != canon_state_norm and status_u != "SOURCE_CONFLICT":
                        raise ValueError(
                            f"State mismatch between external record ('{row_d['external_state']}') and canonical market ('{mkt_state}'). Use SOURCE_CONFLICT if sources disagree."
                        )

                if status_u == "CONFIRMED_DUPLICATE":
                    if not dup_ids and len(cand_ids) > 1:
                        dup_ids = [c for c in cand_ids if c != target_id]
                    if not dup_ids:
                        raise ValueError("CONFIRMED_DUPLICATE requires at least one duplicate canonical market ID alongside the primary survivor.")
                    if target_id in dup_ids:
                        raise ValueError("Primary matched_market_id cannot also appear in duplicate_market_ids.")
                    for did in dup_ids:
                        dm = mconn.execute("SELECT market_id FROM agricultural_markets WHERE market_id = ?", (did,)).fetchone()
                        if dm is None:
                            raise ValueError(f"Duplicate canonical market_id '{did}' does not exist.")
                        if cand_ids and did not in cand_ids:
                            raise ValueError(f"Duplicate canonical market_id '{did}' does not belong to queue candidate set.")

            # Step 1: Durable operation journal STARTED
            conn.execute(
                """
                INSERT INTO market_identity_review_operations (
                    op_id, review_id, actor_user_id, operation_type, idempotency_key,
                    status, payload_json, linked_batch_id, error_detail, created_at, updated_at
                ) VALUES (?, ?, ?, 'RESOLVE', ?, 'STARTED', ?, '', '', ?, ?)
                """,
                (
                    op_id,
                    review_id,
                    admin_user_id,
                    req.idempotency_key or None,
                    json.dumps(
                        {
                            "resolution_status": status_u,
                            "matched_market_id": target_id,
                            "duplicate_market_ids": dup_ids,
                            "apply_coordinates": req.apply_coordinates,
                        }
                    ),
                    now_iso,
                    now_iso,
                ),
            )
            if _fail_after_step == "AFTER_OP_START":
                raise RuntimeError("Injected interruption AFTER_OP_START")

            # Step 2: Optional coordinate staging & approval on the SAME connection
            staged_batch_id = ""
            grants_coords = (
                (status_u in ("CONFIRMED_DISTINCT", "APPROVED_MATCH") and req.apply_coordinates)
                or status_u == "APPROVED_CANDIDATE"
            )
            if grants_coords:
                if row_d.get("external_lat") is None or row_d.get("external_lng") is None:
                    raise ValueError("External queue record has no valid coordinates to promote.")
                lat_v, lng_v = validate_wgs84_coordinate(row_d["external_lat"], row_d["external_lng"])
                prop_status = "CANDIDATE" if status_u == "APPROVED_CANDIDATE" else "VERIFIED"
                if status_u in ("CONFIRMED_DISTINCT", "APPROVED_MATCH") and row_d["match_classification"] == "GEOMETRY_REJECTED":
                    if row_d.get("rejection_category") in ("DUPLICATE_COORDS_OR_SAME_GEOMETRY", "CHECK_STATE_MISMATCH"):
                        raise ReviewConflictError(
                            f"Cannot promote {row_d.get('rejection_category')} item coordinates directly to VERIFIED; resolve identity without coordinate promotion or use GEOMETRY_RECHECK."
                        )

                batch = self.geo_intel.stage_dry_run_in_conn(
                    conn,
                    actor_user_id=admin_user_id,
                    req=EnrichmentDryRunRequest(
                        source_name=f"Review Resolution ({row_d['source_id']})",
                        source_reference=f"{row_d['source_id']}#{row_d['external_record_id']}",
                        verification_method="ADMIN_IDENTITY_REVIEW_RESOLUTION",
                        notes=req.notes,
                        rows=[
                            EnrichmentRowInput(
                                market_id=target_id,
                                market_name=str(row_d["external_market_name"]),
                                state=str(mkt_state or row_d["external_state"]),
                                district=str(base_mkt.get("admin_level_2") or row_d["external_district"]) if base_mkt else str(row_d["external_district"]),
                                country_iso2=mkt_country or "IN",
                                lat=lat_v,
                                lng=lng_v,
                                coordinate_granularity="market_point",
                                proposed_status=prop_status,
                                source_reference=f"{row_d['source_id']}#{row_d['external_record_id']}",
                            )
                        ],
                    ),
                )
                staged_batch_id = str(batch["id"])
                conn.execute(
                    "UPDATE market_identity_review_operations SET status = 'BATCH_STAGED', linked_batch_id = ?, updated_at = ? WHERE op_id = ?",
                    (staged_batch_id, now_iso, op_id),
                )
                if _fail_after_step == "AFTER_BATCH_STAGE":
                    raise RuntimeError("Injected interruption AFTER_BATCH_STAGE")

                first_item = batch["items"][0] if batch["items"] else {}
                disp = str(first_item.get("stage_disposition") or "")
                if disp in ("CONFLICT_HOLD", "REJECTED_INVALID"):
                    raise ReviewConflictError(
                        str(first_item.get("validation_reason") or "Coordinate failed geometry or conflict check.")
                    )
                if disp.startswith("PROPOSED_"):
                    approved = self.geo_intel.approve_batch_in_conn(
                        conn,
                        staged_batch_id,
                        admin_user_id=admin_user_id,
                        notes=f"Approved via P1.9 review {review_id}: {req.notes}",
                    )
                    staged_batch_id = str(approved["id"])
                conn.execute(
                    "UPDATE market_identity_review_operations SET status = 'APPLIED', linked_batch_id = ?, updated_at = ? WHERE op_id = ?",
                    (staged_batch_id, now_iso, op_id),
                )
                if _fail_after_step == "AFTER_BATCH_APPROVE":
                    raise RuntimeError("Injected interruption AFTER_BATCH_APPROVE")

            # Step 3: Immutable pre/post resolution history snapshot (inserted before duplicate FK children)
            ver_after = ver_before + 1
            conn.execute(
                """
                INSERT INTO market_identity_review_resolutions (
                    id, review_id, op_id, action_type, previous_resolution_status, new_resolution_status,
                    previous_matched_market_id, new_matched_market_id, duplicate_market_ids_json,
                    previous_resolution_note, new_resolution_note, evidence_refs_json, applied_batch_id,
                    actor_user_id, version_before, version_after, created_at
                ) VALUES (?, ?, ?, 'RESOLVE', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    res_id,
                    review_id,
                    op_id,
                    prev_status,
                    status_u,
                    str(row_d.get("matched_market_id") or ""),
                    target_id,
                    json.dumps(dup_ids),
                    str(row_d.get("resolution_note") or ""),
                    req.notes,
                    json.dumps(req.evidence_refs),
                    staged_batch_id,
                    admin_user_id,
                    ver_before,
                    ver_after,
                    now_iso,
                ),
            )
            if _fail_after_step == "AFTER_RESOLUTION_INSERT":
                raise RuntimeError("Injected interruption AFTER_RESOLUTION_INSERT")

            # Step 4: Non-destructive duplicate relationships (agropulse_app.db only)
            if status_u == "CONFIRMED_DUPLICATE":
                for did in dup_ids:
                    link_id = f"duplink_{uuid.uuid4().hex[:14]}"
                    conn.execute(
                        """
                        INSERT INTO market_identity_duplicate_links (
                            id, primary_market_id, duplicate_market_id, review_id, resolution_id,
                            source_id, evidence_note, created_by_user_id, created_at, active
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                        """,
                        (link_id, target_id, did, review_id, res_id, row_d["source_id"], req.notes, admin_user_id, now_iso),
                    )
                if _fail_after_step == "AFTER_DUP_LINK":
                    raise RuntimeError("Injected interruption AFTER_DUP_LINK")

            # Step 5: Queue update & COMPLETED journal state
            conn.execute(
                """
                UPDATE market_identity_review_queue
                SET resolution_status = ?,
                    matched_market_id = CASE WHEN ? != '' THEN ? ELSE matched_market_id END,
                    duplicate_group_ids_json = CASE WHEN ? = 'CONFIRMED_DUPLICATE' THEN ? ELSE duplicate_group_ids_json END,
                    resolution_note = ?,
                    resolved_by_user_id = ?,
                    resolved_at = ?,
                    version = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    status_u,
                    target_id,
                    target_id,
                    status_u,
                    json.dumps(dup_ids),
                    req.notes,
                    admin_user_id,
                    now_iso,
                    ver_after,
                    now_iso,
                    review_id,
                ),
            )
            conn.execute(
                "UPDATE market_identity_review_operations SET status = 'COMPLETED', updated_at = ? WHERE op_id = ?",
                (now_iso, op_id),
            )
            updated = conn.execute("SELECT * FROM market_identity_review_queue WHERE id = ?", (review_id,)).fetchone()
        out = self._deserialize_queue_row(updated)
        out["applied_batch_id"] = staged_batch_id
        out["resolution_id"] = res_id
        out["operation_id"] = op_id
        out["idempotent_replay"] = False
        return out

    def rollback_review_item(
        self,
        review_id: str,
        *,
        admin_user_id: str,
        req: ReviewRollbackRequest,
    ) -> Dict[str, Any]:
        """Atomically reverse the latest non-rolled-back resolution for a review item."""
        now_iso = datetime.now(timezone.utc).isoformat()
        op_id = f"revop_{uuid.uuid4().hex[:14]}"
        rb_res_id = f"revres_{uuid.uuid4().hex[:14]}"

        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            row = conn.execute("SELECT * FROM market_identity_review_queue WHERE id = ?", (review_id,)).fetchone()
            if row is None:
                raise LookupError(f"Review queue item '{review_id}' not found.")
            row_d = self._deserialize_queue_row(row)
            ver_before = int(row_d["version"])
            if req.expected_version is not None and ver_before != req.expected_version:
                raise ReviewConflictError(
                    f"Version conflict on rollback of '{review_id}': expected v{req.expected_version}, found v{ver_before}."
                )

            latest = conn.execute(
                """
                SELECT * FROM market_identity_review_resolutions
                WHERE review_id = ? AND action_type = 'RESOLVE' AND rolled_back_at IS NULL
                ORDER BY created_at DESC LIMIT 1
                """,
                (review_id,),
            ).fetchone()
            if latest is None:
                raise ReviewConflictError(f"Review item '{review_id}' has no active resolution to roll back.")

            conn.execute(
                """
                INSERT INTO market_identity_review_operations (
                    op_id, review_id, actor_user_id, operation_type, idempotency_key,
                    status, payload_json, linked_batch_id, error_detail, created_at, updated_at
                ) VALUES (?, ?, ?, 'ROLLBACK', NULL, 'STARTED', ?, ?, '', ?, ?)
                """,
                (op_id, review_id, admin_user_id, json.dumps({"target_resolution_id": latest["id"]}), str(latest["applied_batch_id"] or ""), now_iso, now_iso),
            )

            batch_id = str(latest["applied_batch_id"] or "")
            if batch_id:
                b_row = conn.execute("SELECT status FROM geo_enrichment_batches WHERE id = ?", (batch_id,)).fetchone()
                if b_row is not None and str(b_row["status"]) == "APPROVED":
                    self.geo_intel.rollback_batch_in_conn(
                        conn,
                        batch_id,
                        admin_user_id=admin_user_id,
                        notes=f"Rolled back by review reversal {rb_res_id}: {req.notes}",
                    )

            conn.execute(
                """
                UPDATE market_identity_duplicate_links
                SET active = 0, deactivated_at = ?, deactivated_by_user_id = ?, deactivation_reason = ?
                WHERE review_id = ? AND resolution_id = ? AND active = 1
                """,
                (now_iso, admin_user_id, req.notes, review_id, latest["id"]),
            )
            conn.execute(
                """
                UPDATE market_identity_review_resolutions
                SET rolled_back_at = ?, rolled_back_by_user_id = ?, rollback_reason = ?
                WHERE id = ?
                """,
                (now_iso, admin_user_id, req.notes, latest["id"]),
            )
            ver_after = ver_before + 1
            prev_status = str(latest["previous_resolution_status"])
            prev_matched = str(latest["previous_matched_market_id"] or "")
            prev_note = str(latest["previous_resolution_note"] or "")

            conn.execute(
                """
                INSERT INTO market_identity_review_resolutions (
                    id, review_id, op_id, action_type, previous_resolution_status, new_resolution_status,
                    previous_matched_market_id, new_matched_market_id, duplicate_market_ids_json,
                    previous_resolution_note, new_resolution_note, evidence_refs_json, applied_batch_id,
                    actor_user_id, version_before, version_after, created_at
                ) VALUES (?, ?, ?, 'ROLLBACK', ?, ?, ?, ?, '[]', ?, ?, '[]', ?, ?, ?, ?, ?)
                """,
                (
                    rb_res_id,
                    review_id,
                    op_id,
                    str(row_d["resolution_status"]),
                    prev_status,
                    str(row_d.get("matched_market_id") or ""),
                    prev_matched,
                    str(row_d.get("resolution_note") or ""),
                    req.notes,
                    batch_id,
                    admin_user_id,
                    ver_before,
                    ver_after,
                    now_iso,
                ),
            )
            conn.execute(
                """
                UPDATE market_identity_review_queue
                SET resolution_status = ?,
                    matched_market_id = ?,
                    duplicate_group_ids_json = '[]',
                    resolution_note = ?,
                    resolved_by_user_id = CASE WHEN ? = 'PENDING' THEN NULL ELSE resolved_by_user_id END,
                    resolved_at = CASE WHEN ? = 'PENDING' THEN NULL ELSE resolved_at END,
                    version = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (prev_status, prev_matched, prev_note, prev_status, prev_status, ver_after, now_iso, review_id),
            )
            conn.execute(
                "UPDATE market_identity_review_operations SET status = 'COMPLETED', updated_at = ? WHERE op_id = ?",
                (now_iso, op_id),
            )
            updated = conn.execute("SELECT * FROM market_identity_review_queue WHERE id = ?", (review_id,)).fetchone()
        out = self._deserialize_queue_row(updated)
        out["rolled_back_resolution_id"] = str(latest["id"])
        out["rollback_event_id"] = rb_res_id
        return out

    def list_review_history(
        self,
        *,
        review_id: Optional[str] = None,
        actor_user_id: Optional[str] = None,
        action_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        clauses = ["1=1"]
        params: List[Any] = []
        if review_id:
            clauses.append("r.review_id = ?")
            params.append(review_id.strip())
        if actor_user_id:
            clauses.append("r.actor_user_id = ?")
            params.append(actor_user_id.strip())
        if action_type:
            clauses.append("r.action_type = ?")
            params.append(action_type.strip().upper())
        where = " AND ".join(clauses)
        with self.app_db.connect(write=False) as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM market_identity_review_resolutions r WHERE {where}", params).fetchone()[0]
            rows = conn.execute(
                f"""
                SELECT r.*, q.external_market_name, q.external_state, q.external_district,
                       COALESCE(u.email, '') AS actor_email, COALESCE(u.display_name, '') AS actor_name
                FROM market_identity_review_resolutions r
                LEFT JOIN market_identity_review_queue q ON q.id = r.review_id
                LEFT JOIN users u ON u.id = r.actor_user_id
                WHERE {where}
                ORDER BY r.created_at DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
        items = []
        for r in rows:
            d = dict(r)
            d["duplicate_market_ids"] = json.loads(d.pop("duplicate_market_ids_json", "[]") or "[]")
            d["evidence_refs"] = json.loads(d.pop("evidence_refs_json", "[]") or "[]")
            items.append(d)
        return {"total": int(total), "limit": limit, "offset": offset, "items": items}

    def reconcile_interrupted_operations(self) -> Dict[str, Any]:
        """Inspect and mark stale non-terminal journal rows left from interrupted executions."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            stuck = conn.execute(
                "SELECT * FROM market_identity_review_operations WHERE status IN ('STARTED', 'BATCH_STAGED', 'APPLIED')"
            ).fetchall()
            reconciled = 0
            for op in stuck:
                res_exists = conn.execute(
                    "SELECT id FROM market_identity_review_resolutions WHERE op_id = ?",
                    (op["op_id"],),
                ).fetchone()
                new_status = "COMPLETED" if res_exists is not None else "FAILED"
                conn.execute(
                    "UPDATE market_identity_review_operations SET status = ?, error_detail = ?, updated_at = ? WHERE op_id = ?",
                    (new_status, "" if res_exists else "Reconciled incomplete operation safely.", now_iso, op["op_id"]),
                )
                reconciled += 1
        return {"inspected_incomplete": len(stuck), "reconciled": reconciled}

    def list_pilot_runs(self, *, limit: int = 10) -> List[Dict[str, Any]]:
        with self.app_db.connect(write=False) as conn:
            rows = conn.execute(
                "SELECT * FROM geo_pilot_runs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["pilot_states"] = json.loads(d.pop("pilot_states_json", "[]") or "[]")
            d["summary"] = json.loads(d.pop("summary_json", "{}") or "{}")
            out.append(d)
        return out

    def get_acquisition_analytics(self) -> Dict[str, Any]:
        """Dynamic real analytics payload for Recharts dashboards (zero hardcoded percentages)."""
        cov = self.geo_intel.get_coverage_summary()
        batches = self.geo_intel.list_batches(limit=25)
        pilots = self.list_pilot_runs(limit=15)
        sources = self.list_sources()
        with self.app_db.connect(write=False) as conn:
            rev_cls = [
                {"classification": str(r[0]), "count": int(r[1])}
                for r in conn.execute(
                    "SELECT match_classification, COUNT(*) FROM market_identity_review_queue GROUP BY match_classification"
                ).fetchall()
            ]
            rev_status = [
                {"status": str(r[0]), "count": int(r[1])}
                for r in conn.execute(
                    "SELECT resolution_status, COUNT(*) FROM market_identity_review_queue GROUP BY resolution_status"
                ).fetchall()
            ]
            geom_rows = conn.execute(
                "SELECT resolution_note, candidate_market_ids_json FROM market_identity_review_queue WHERE match_classification = 'GEOMETRY_REJECTED'"
            ).fetchall()
            hist_rows = [
                {"batch_id": str(r["id"]), "created_at": str(r["created_at"])[:10], "status": str(r["status"]), "source_name": str(r["source_name"]), "counts": json.loads(r["counts_json"] or "{}")}
                for r in conn.execute(
                    "SELECT id, created_at, status, source_name, counts_json FROM geo_enrichment_batches ORDER BY created_at ASC LIMIT 25"
                ).fetchall()
            ]
            all_q_rows = conn.execute(
                "SELECT pilot_state, external_district, resolution_status, created_at, assigned_to_user_id FROM market_identity_review_queue"
            ).fetchall()
            workload_rows = conn.execute(
                """
                SELECT q.assigned_to_user_id, COALESCE(u.email, '') AS email, COALESCE(u.display_name, '') AS full_name,
                       COUNT(*) AS assigned_count,
                       SUM(CASE WHEN q.resolution_status = 'PENDING' THEN 1 ELSE 0 END) AS pending_count
                FROM market_identity_review_queue q
                LEFT JOIN users u ON u.id = q.assigned_to_user_id
                WHERE q.assigned_to_user_id IS NOT NULL AND q.assigned_to_user_id != ''
                GROUP BY q.assigned_to_user_id
                """
            ).fetchall()
            res_action_counts = {
                str(r[0]): int(r[1])
                for r in conn.execute(
                    "SELECT action_type, COUNT(*) FROM market_identity_review_resolutions GROUP BY action_type"
                ).fetchall()
            }
            active_dup_links = int(
                conn.execute("SELECT COUNT(*) FROM market_identity_duplicate_links WHERE active = 1").fetchone()[0]
            )

        now_dt = datetime.now(timezone.utc)
        age_buckets = {"under_24h": 0, "days_1_to_7": 0, "over_7d": 0}
        state_backlog: Counter[str] = Counter()
        for qr in all_q_rows:
            st_r = str(qr["resolution_status"])
            if st_r in ("PENDING", "NEEDS_MORE_EVIDENCE", "GEOMETRY_RECHECK", "SOURCE_CONFLICT"):
                state_backlog[str(qr["pilot_state"] or "Unknown")] += 1
                try:
                    cdt = datetime.fromisoformat(str(qr["created_at"]).replace("Z", "+00:00"))
                    if cdt.tzinfo is None:
                        cdt = cdt.replace(tzinfo=timezone.utc)
                    age_h = (now_dt - cdt).total_seconds() / 3600.0
                    if age_h < 24.0:
                        age_buckets["under_24h"] += 1
                    elif age_h <= 168.0:
                        age_buckets["days_1_to_7"] += 1
                    else:
                        age_buckets["over_7d"] += 1
                except ValueError:
                    age_buckets["days_1_to_7"] += 1

        review_queue_analytics = {
            "total_queue_items": len(all_q_rows),
            "pending_count": sum(1 for r in all_q_rows if r["resolution_status"] == "PENDING"),
            "open_backlog_count": sum(
                1 for r in all_q_rows if r["resolution_status"] in ("PENDING", "NEEDS_MORE_EVIDENCE", "GEOMETRY_RECHECK", "SOURCE_CONFLICT")
            ),
            "total_resolutions": res_action_counts.get("RESOLVE", 0),
            "total_rollbacks": res_action_counts.get("ROLLBACK", 0),
            "active_duplicate_links": active_dup_links,
            "ageing_buckets": age_buckets,
            "backlog_by_state": [{"state": st, "count": cnt} for st, cnt in state_backlog.most_common()],
            "reviewer_workload": [dict(wr) for wr in workload_rows],
        }

        rej_row_counts: Counter[str] = Counter()
        rej_canon_counts: Counter[str] = Counter()
        for gr in geom_rows:
            cat = classify_geometry_rejection_reason(str(gr["resolution_note"] or ""))
            cids = json.loads(gr["candidate_market_ids_json"] or "[]")
            rej_row_counts[cat] += 1
            rej_canon_counts[cat] += len(cids)

        rejection_breakdown_series = [
            {
                "category": cat,
                "queue_items": int(cnt),
                "affected_canonical_markets": int(rej_canon_counts[cat]),
            }
            for cat, cnt in sorted(rej_row_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]

        # Milestone cumulative verified progression computed strictly from approved enrichment batches
        running_verified = 0
        milestone_progression = [{"step": "Baseline (Seed)", "verified_points": 0, "batch_id": "baseline"}]
        for idx_b, h in enumerate(hist_rows, start=1):
            if h["status"] == "APPROVED":
                added = int((h["counts"] or {}).get("APPLIED") or 0)
                running_verified += added
                milestone_progression.append(
                    {
                        "step": f"Batch #{idx_b} ({h['created_at']})",
                        "verified_points": running_verified,
                        "added_points": added,
                        "batch_id": h["batch_id"],
                    }
                )

        source_freshness_series = [
            {
                "source_id": s["source_id"],
                "source_name": s["source_name"],
                "publication_date": s["source_publication_date"],
                "last_acquisition_at": s["last_acquisition_at"],
                "last_successful_verification_at": s["last_successful_verification_at"],
                "verified_market_count": s["verified_market_count"],
                "acquisition_status": s["acquisition_status"],
                "freshness_status": s["freshness_status"],
            }
            for s in sources
        ]

        verification_distribution = [
            {"status": "VERIFIED", "count": cov["verified_point_count"]},
            {"status": "UNVERIFIED", "count": cov["unverified_centroid_count"]},
            {"status": "CANDIDATE", "count": cov["candidate_count"]},
            {"status": "CONFLICTED", "count": cov["conflicted_count"]},
            {"status": "UNLOCATED", "count": cov["unlocated_count"]},
        ]
        state_chart = [
            {
                "state": s["state"],
                "total_markets": s["total_markets"],
                "verified_points": s["verified_point_count"],
                "centroid_only": s["unverified_centroid_count"],
                "unlocated": s["unlocated_count"],
                "verified_pct": round((s["verified_point_count"] / s["total_markets"]) * 100.0, 2)
                if s["total_markets"] > 0
                else 0.0,
            }
            for s in cov["state_breakdown"]
        ]

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "coverage_summary": cov,
            "verification_distribution": verification_distribution,
            "state_coverage_series": state_chart,
            "source_contribution_series": cov["source_breakdown"],
            "source_freshness_series": source_freshness_series,
            "review_classification_series": rev_cls,
            "review_resolution_series": rev_status,
            "rejection_breakdown_series": rejection_breakdown_series,
            "enrichment_history_series": hist_rows,
            "milestone_coverage_progression": milestone_progression,
            "recent_batches": batches,
            "recent_pilot_runs": pilots,
            "review_queue_analytics": review_queue_analytics,
            "quality_issues_summary": cov["quality_issues_summary"],
        }
