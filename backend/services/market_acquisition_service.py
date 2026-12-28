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
    normalize_market_identity_name,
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
RESOLUTION_STATUSES = ("PENDING", "APPROVED_MATCH", "APPROVED_CANDIDATE", "REJECTED", "DEFERRED")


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
    notes: str = Field("", max_length=240)

    @field_validator("resolution_status")
    @classmethod
    def val_status(cls, v: str) -> str:
        s = str(v or "").strip().upper()
        if s not in ("APPROVED_MATCH", "APPROVED_CANDIDATE", "REJECTED", "DEFERRED"):
            raise ValueError("Invalid resolution_status.")
        return s

    @field_validator("matched_market_id", "notes")
    @classmethod
    def clean_txt(cls, v: str) -> str:
        return _clean_note(v, max_len=240)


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

    def list_review_queue(
        self,
        *,
        resolution_status: Optional[str] = None,
        match_classification: Optional[str] = None,
        pilot_state: Optional[str] = None,
        pilot_district: Optional[str] = None,
        search: Optional[str] = None,
        rejection_category: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        clauses = ["1=1"]
        params: List[Any] = []
        if resolution_status:
            clauses.append("resolution_status = ?")
            params.append(resolution_status.strip().upper())
        if match_classification:
            clauses.append("match_classification = ?")
            params.append(match_classification.strip().upper())
        if pilot_state:
            clauses.append("(LOWER(pilot_state) = ? OR LOWER(external_state) = ?)")
            ps_l = pilot_state.strip().lower()
            params.extend([ps_l, ps_l])
        if pilot_district:
            clauses.append("LOWER(external_district) LIKE ?")
            params.append(f"%{pilot_district.strip().lower()}%")
        if search:
            clauses.append(
                "(LOWER(external_market_name) LIKE ? OR LOWER(external_district) LIKE ? OR LOWER(candidate_market_ids_json) LIKE ? OR LOWER(resolution_note) LIKE ?)"
            )
            q_like = f"%{search.strip().lower()}%"
            params.extend([q_like, q_like, q_like, q_like])
        where = " AND ".join(clauses)
        with self.app_db.connect(write=False) as conn:
            all_matching = conn.execute(
                f"SELECT * FROM market_identity_review_queue WHERE {where} ORDER BY created_at DESC",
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
            d = dict(r)
            d["candidate_market_ids"] = json.loads(d.pop("candidate_market_ids_json", "[]") or "[]")
            d["affected_canonical_count"] = len(d["candidate_market_ids"])
            cat = (
                classify_geometry_rejection_reason(d.get("resolution_note") or "")
                if d.get("match_classification") == "GEOMETRY_REJECTED"
                else None
            )
            d["rejection_category"] = cat
            if rej_cat_u and cat != rej_cat_u:
                continue
            enriched.append(d)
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

    def resolve_review_item(
        self,
        review_id: str,
        *,
        admin_user_id: str,
        req: ReviewResolutionRequest,
    ) -> Dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.app_db.connect(write=False) as conn:
            row = conn.execute("SELECT * FROM market_identity_review_queue WHERE id = ?", (review_id,)).fetchone()
        if row is None:
            raise LookupError(f"Review queue item '{review_id}' not found.")
        row_d = dict(row)

        staged_batch_id = ""
        if req.resolution_status in ("APPROVED_MATCH", "APPROVED_CANDIDATE"):
            target_id = req.matched_market_id.strip()
            if not target_id:
                raise ValueError("matched_market_id is required when approving a review item.")
            lat_v, lng_v = validate_wgs84_coordinate(row_d["external_lat"], row_d["external_lng"])
            prop_status = "VERIFIED" if req.resolution_status == "APPROVED_MATCH" else "CANDIDATE"
            batch = self.geo_intel.stage_dry_run_batch(
                actor_user_id=admin_user_id,
                req=EnrichmentDryRunRequest(
                    source_name=f"Review Resolution ({row_d['source_id']})",
                    source_reference=f"{row_d['source_id']}#{row_d['external_record_id']}",
                    verification_method="ADMIN_IDENTITY_REVIEW_RESOLUTION",
                    notes=req.notes or f"Resolved review {review_id}",
                    rows=[
                        EnrichmentRowInput(
                            market_id=target_id,
                            market_name=str(row_d["external_market_name"]),
                            state=str(row_d["external_state"]),
                            district=str(row_d["external_district"]),
                            country_iso2="IN",
                            lat=lat_v,
                            lng=lng_v,
                            coordinate_granularity="market_point",
                            proposed_status=prop_status,
                            source_reference=f"{row_d['source_id']}#{row_d['external_record_id']}",
                        )
                    ],
                ),
            )
            approved = self.geo_intel.approve_batch(
                batch["id"],
                admin_user_id=admin_user_id,
                notes=f"Approved via review queue {review_id}",
            )
            staged_batch_id = str(approved["id"])

        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            conn.execute(
                """
                UPDATE market_identity_review_queue
                SET resolution_status = ?,
                    matched_market_id = CASE WHEN ? != '' THEN ? ELSE matched_market_id END,
                    resolution_note = CASE WHEN ? != '' THEN ? ELSE resolution_note END,
                    resolved_by_user_id = ?,
                    resolved_at = ?
                WHERE id = ?
                """,
                (
                    req.resolution_status,
                    req.matched_market_id,
                    req.matched_market_id,
                    req.notes,
                    req.notes,
                    admin_user_id,
                    now_iso,
                    review_id,
                ),
            )
            updated = dict(conn.execute("SELECT * FROM market_identity_review_queue WHERE id = ?", (review_id,)).fetchone())
        updated["candidate_market_ids"] = json.loads(updated.pop("candidate_market_ids_json", "[]") or "[]")
        updated["applied_batch_id"] = staged_batch_id
        return updated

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
            "quality_issues_summary": cov["quality_issues_summary"],
        }
