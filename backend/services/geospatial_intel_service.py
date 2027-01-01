"""
P1.6 Verified Market Geospatial Intelligence Service.

Provides:
- Canonical market identity normalization & same-district duplicate detection (preserving canonical market_ids).
- Read-only market quality audit across `agropulse_market.db` (`2,361` markets baseline, `DELETE` mode untouched).
- Structured coordinate verification & provenance overlay in `agropulse_app.db` (v5):
  VERIFIED | CANDIDATE | UNVERIFIED | CONFLICTED | UNLOCATED.
- Never infers coordinates from names alone, never treats `district_centroid` / random points
  as `VERIFIED` market points, and never auto-promotes `CANDIDATE` evidence.
- Repeatable, auditable dry-run -> admin approval -> transactional rollback enrichment pipeline
  with CSV formula-injection protection, boundary sanity checks, and evidence-strength conflict guards.
- Geographically eligible Haversine comparisons strictly between `VERIFIED` point pairs without
  inferring logistics costs or travel time.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import html
import io
import json
import math
from pathlib import Path
import re
import sqlite3
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.app_db import AppDatabase
from services.cross_mandi_service import haversine_km
from services.geo_boundary_importer import point_in_geometry
from services.mandi_registry import (
    GENERIC_MARKET_SUFFIXES,
    STATE_OFFICIAL_ALIASES,
    normalize_district_token,
    normalize_geo_token,
    normalize_state_token,
)
from services.market_repository import get_market_db_path


COORD_STATUSES = ("VERIFIED", "CANDIDATE", "UNVERIFIED", "CONFLICTED", "UNLOCATED")
GRANULARITY_VALUES = ("market_point", "district_centroid", "state_centroid", "none")

EVIDENCE_STRENGTH: Dict[str, int] = {
    "VERIFIED": 100,
    "CANDIDATE": 60,
    "UNVERIFIED": 40,
    "CONFLICTED": 20,
    "UNLOCATED": 0,
}

# Distance threshold beyond which divergent verified vs existing point coordinates are flagged CONFLICTED.
CONFLICT_DISTANCE_KM = 5.0
MAX_BATCH_ROWS = 5000
MAX_CSV_BYTES = 2 * 1024 * 1024

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _clean_text(value: Any, max_len: int = 240, *, reject_formula: bool = True) -> str:
    raw = _CONTROL_CHAR_RE.sub("", str(value or "").strip())
    if reject_formula and raw and raw[0] in _FORMULA_PREFIXES:
        raise ValueError("Input rejected by spreadsheet/CSV formula-injection safety policy.")
    return html.escape(raw[:max_len], quote=True)


def normalize_market_identity_name(name: str) -> str:
    """Normalize a market name by stripping generic APMC/Mandi tokens for candidate-duplicate auditing."""
    s = normalize_geo_token(name)
    for suf in GENERIC_MARKET_SUFFIXES + ("rythu bazar", "yard"):
        s = re.sub(rf"(^|\s){re.escape(suf)}(\s|$)", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def validate_wgs84_coordinate(lat: Any, lng: Any) -> Tuple[float, float]:
    """Validate finite non-null WGS84 coordinates and reject (0,0) null-island sentinel."""
    if lat is None or lng is None or str(lat).strip() == "" or str(lng).strip() == "":
        raise ValueError("Both latitude and longitude are required.")
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError) as exc:
        raise ValueError("Latitude and longitude must be valid numbers.") from exc
    if not (math.isfinite(lat_f) and math.isfinite(lng_f)):
        raise ValueError("Latitude and longitude must be finite numbers.")
    if lat_f < -90.0 or lat_f > 90.0 or lng_f < -180.0 or lng_f > 180.0:
        raise ValueError(f"Coordinates out of WGS84 range: ({lat_f}, {lng_f}).")
    if abs(lat_f) < 1e-6 and abs(lng_f) < 1e-6:
        raise ValueError("Null-island sentinel coordinate (0, 0) is rejected.")
    return round(lat_f, 6), round(lng_f, 6)


# =============================================================================
# PYDANTIC REQUEST SCHEMAS (strict extra="forbid")
# =============================================================================


class EnrichmentRowInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_id: str = Field("", max_length=180)
    market_name: str = Field("", max_length=160)
    state: str = Field("", max_length=120)
    district: str = Field("", max_length=120)
    country_iso2: str = Field("IN", min_length=2, max_length=2)
    lat: Optional[float] = None
    lng: Optional[float] = None
    coordinate_granularity: str = Field("market_point")
    proposed_status: str = Field("CANDIDATE")
    source_reference: str = Field("", max_length=300)
    confidence_classification: str = Field("CANDIDATE_REVIEW", max_length=64)
    notes: str = Field("", max_length=240)

    @field_validator("market_id", "market_name", "state", "district", "source_reference", "notes")
    @classmethod
    def check_safe_text(cls, v: str) -> str:
        return _clean_text(v, max_len=300, reject_formula=True)

    @field_validator("country_iso2")
    @classmethod
    def norm_iso2(cls, v: str) -> str:
        return _clean_text(v, max_len=2, reject_formula=True).upper()

    @field_validator("coordinate_granularity")
    @classmethod
    def check_granularity(cls, v: str) -> str:
        cleaned = str(v or "").strip().lower()
        if cleaned not in GRANULARITY_VALUES:
            raise ValueError(f"coordinate_granularity must be one of {list(GRANULARITY_VALUES)}.")
        return cleaned

    @field_validator("proposed_status")
    @classmethod
    def check_status(cls, v: str) -> str:
        cleaned = str(v or "").strip().upper()
        if cleaned not in COORD_STATUSES:
            raise ValueError(f"proposed_status must be one of {list(COORD_STATUSES)}.")
        return cleaned


class EnrichmentDryRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_name: str = Field(..., min_length=2, max_length=160)
    source_reference: str = Field("", max_length=300)
    verification_method: str = Field("ADMIN_CONTROLLED_IMPORT", min_length=2, max_length=80)
    notes: str = Field("", max_length=300)
    rows: List[EnrichmentRowInput] = Field(..., min_length=1, max_length=MAX_BATCH_ROWS)

    @field_validator("source_name", "source_reference", "verification_method", "notes")
    @classmethod
    def sanitize_strings(cls, v: str) -> str:
        return _clean_text(v, max_len=300, reject_formula=True)


class EnrichmentActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str = Field("", max_length=300)

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: str) -> str:
        return _clean_text(v, max_len=300, reject_formula=True)


# =============================================================================
# GEOSPATIAL INTELLIGENCE SERVICE
# =============================================================================


class GeospatialIntelligenceService:
    """Market coordinate provenance, quality audit, staging/approval pipeline & geographic APIs."""

    def __init__(self, *, app_db: AppDatabase, market_db_path: Optional[Path] = None) -> None:
        self.app_db = app_db
        self.market_db_path = Path(market_db_path) if market_db_path else get_market_db_path()

    def _connect_market_ro(self) -> sqlite3.Connection:
        if not self.market_db_path.exists():
            raise FileNotFoundError(f"Market database not found: {self.market_db_path}")
        conn = sqlite3.connect(f"file:{self.market_db_path.as_posix()}?mode=ro", uri=True, timeout=15.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _load_overlay_map_in_conn(self, conn: sqlite3.Connection) -> Dict[str, Dict[str, Any]]:
        rows = conn.execute("SELECT * FROM market_coordinate_verifications").fetchall()
        out: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            d = dict(r)
            try:
                d["candidate_coords"] = json.loads(d.pop("candidate_coords_json", "[]") or "[]")
            except json.JSONDecodeError:
                d["candidate_coords"] = []
            out[str(d["market_id"])] = d
        return out

    def _load_overlay_map(self) -> Dict[str, Dict[str, Any]]:
        with self.app_db.connect(write=False) as conn:
            return self._load_overlay_map_in_conn(conn)

    def _classify_market_row(
        self,
        raw: Dict[str, Any],
        overlay: Optional[Dict[str, Any]],
        *,
        latest_obs: Optional[Dict[str, Any]] = None,
        admin_level_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Combine read-only baseline row from `agropulse_market.db` with `agropulse_app.db`
        verification overlay cleanly without ever upgrading centroids to VERIFIED points.
        """
        market_id = str(raw["market_id"])
        raw_state = str(raw.get("admin_level_1") or "")
        raw_district = str(raw.get("admin_level_2") or "")
        canonical_state_norm = normalize_state_token(raw_state)
        canonical_district_norm = normalize_district_token(canonical_state_norm, raw_district)
        base_gran = str(raw.get("coordinate_granularity") or "none").lower()
        base_lat = raw.get("lat")
        base_lng = raw.get("lng")
        base_source = str(raw.get("source_id") or "")

        if overlay is not None:
            eff_lat = overlay["lat"]
            eff_lng = overlay["lng"]
            coord_status = str(overlay["verification_status"])
            granularity = str(overlay["coordinate_granularity"])
            source_name = str(overlay["source_name"])
            source_reference = str(overlay.get("source_reference") or "")
            verification_method = str(overlay.get("verification_method") or "")
            verified_at = str(overlay.get("verified_at") or "")
            confidence = str(overlay.get("confidence_classification") or "")
            conflict_notes = str(overlay.get("conflict_notes") or "")
            candidate_coords = overlay.get("candidate_coords") or []
            from_overlay = True
        else:
            from_overlay = False
            conflict_notes = ""
            candidate_coords = []
            if base_lat is not None and base_lng is not None:
                eff_lat = float(base_lat)
                eff_lng = float(base_lng)
                granularity = base_gran if base_gran in GRANULARITY_VALUES else "district_centroid"
                # Never treat district centroids / seed points as VERIFIED market points
                if granularity == "market_point" and str(raw.get("verification_status") or "").upper() == "VERIFIED":
                    coord_status = "VERIFIED"
                    confidence = "HIGH_AUTHORITATIVE"
                else:
                    coord_status = "UNVERIFIED"
                    confidence = "CENTROID_ONLY" if granularity == "district_centroid" else "STATE_CENTROID_ONLY"
                source_name = base_source or "agropulse_registry"
                source_reference = f"agropulse_market.db:{base_source}"
                verification_method = (
                    "LEGACY_DISTRICT_CENTROID_SEED"
                    if granularity == "district_centroid"
                    else "LEGACY_REGISTRY"
                )
                verified_at = str(raw.get("updated_at") or "")
            else:
                eff_lat = None
                eff_lng = None
                granularity = "none"
                coord_status = "UNLOCATED"
                confidence = "UNLOCATED"
                source_name = base_source or "data_gov_in_agmarknet"
                source_reference = f"agropulse_market.db:{base_source}"
                verification_method = "NONE_MISSING_COORDINATES"
                verified_at = str(raw.get("updated_at") or "")

        is_pin_verified = bool(
            coord_status == "VERIFIED"
            and granularity == "market_point"
            and eff_lat is not None
            and eff_lng is not None
        )
        has_any_coords = eff_lat is not None and eff_lng is not None

        aliases_raw = raw.get("aliases_json") or "[]"
        try:
            aliases = json.loads(aliases_raw) if isinstance(aliases_raw, str) else list(aliases_raw)
        except json.JSONDecodeError:
            aliases = []

        return {
            "market_id": market_id,
            "country_iso2": str(raw.get("country_iso2") or ""),
            "admin_area_id": str(raw.get("admin_area_id") or ""),
            "admin_area_level_code": admin_level_code or "",
            "admin_level_1": raw_state,
            "admin_level_2": raw_district,
            "canonical_state_normalized": canonical_state_norm.title() if canonical_state_norm else "",
            "canonical_district_normalized": canonical_district_norm.title() if canonical_district_norm else "",
            "state_spelling_non_canonical": bool(
                raw_state.strip().lower() in STATE_OFFICIAL_ALIASES
            ),
            "market_name": str(raw.get("market_name") or ""),
            "normalized_market_name": normalize_market_identity_name(str(raw.get("market_name") or "")),
            "market_type": str(raw.get("market_type") or ""),
            "aliases": aliases,
            "lat": eff_lat,
            "lng": eff_lng,
            "coordinate_granularity": granularity,
            "coord_verification_status": coord_status,
            "coordinates_verified": is_pin_verified,
            "has_reference_centroid": bool(has_any_coords and not is_pin_verified),
            "confidence_classification": confidence,
            "source_name": source_name,
            "source_reference": source_reference,
            "verification_method": verification_method,
            "verified_at": verified_at,
            "from_verification_overlay": from_overlay,
            "conflict_notes": conflict_notes,
            "candidate_coords": candidate_coords,
            "agmarknet_verified": bool(raw.get("agmarknet_verified")),
            "observation_count": int(raw.get("observation_count") or 0),
            "is_seed": bool(raw.get("is_seed")),
            "latest_observation": latest_obs,
        }

    def _load_latest_observations_by_market(self, conn: sqlite3.Connection) -> Dict[str, Dict[str, Any]]:
        rows = conn.execute(
            """
            SELECT mo.canonical_market_id, mo.arrival_date, mo.commodity, mo.canonical_crop_id,
                   mo.variety, mo.grade, mo.modal_price, mo.price_unit, mo.source_name
            FROM market_observations mo
            JOIN (
                SELECT canonical_market_id, MAX(arrival_date) AS max_d
                FROM market_observations
                WHERE verification_status = 'verified_official'
                  AND canonical_market_id IS NOT NULL
                  AND canonical_market_id != ''
                GROUP BY canonical_market_id
            ) latest
              ON mo.canonical_market_id = latest.canonical_market_id
             AND mo.arrival_date = latest.max_d
            WHERE mo.verification_status = 'verified_official'
            ORDER BY mo.id DESC
            """
        ).fetchall()
        out: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            mid = str(r["canonical_market_id"])
            if mid not in out:
                out[mid] = {
                    "arrival_date": str(r["arrival_date"]),
                    "commodity": str(r["commodity"]),
                    "canonical_crop_id": str(r["canonical_crop_id"] or ""),
                    "variety": str(r["variety"] or ""),
                    "grade": str(r["grade"] or ""),
                    "modal_price": float(r["modal_price"]),
                    "price_unit": str(r["price_unit"] or "INR/quintal"),
                    "source_name": str(r["source_name"] or "AGMARKNET"),
                }
        return out

    def _load_all_classified(
        self,
        *,
        include_latest_obs: bool = False,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, str], Dict[str, Dict[str, Any]]]:
        overlay_map = self._load_overlay_map()
        with self._connect_market_ro() as conn:
            mkt_rows = conn.execute(
                """
                SELECT am.*, aa.level_code AS admin_level_code
                FROM agricultural_markets am
                LEFT JOIN admin_areas aa ON aa.area_id = am.admin_area_id
                ORDER BY am.observation_count DESC, am.market_name ASC
                """
            ).fetchall()
            latest_map = self._load_latest_observations_by_market(conn) if include_latest_obs else {}
        classified: List[Dict[str, Any]] = []
        norm_groups: Dict[Tuple[str, str, str, str], List[str]] = defaultdict(list)
        for r in mkt_rows:
            rd = dict(r)
            mid = str(rd["market_id"])
            item = self._classify_market_row(
                rd,
                overlay_map.get(mid),
                latest_obs=latest_map.get(mid),
                admin_level_code=str(rd.get("admin_level_code") or ""),
            )
            classified.append(item)
            norm_key = (
                item["country_iso2"],
                item["canonical_state_normalized"].lower(),
                item["canonical_district_normalized"].lower(),
                item["normalized_market_name"],
            )
            if norm_key[3]:
                norm_groups[norm_key].append(mid)

        dup_map: Dict[str, List[str]] = {}
        for ids in norm_groups.values():
            if len(ids) > 1:
                for mid in ids:
                    dup_map[mid] = [other for other in ids if other != mid]

        for item in classified:
            siblings = dup_map.get(item["market_id"], [])
            item["potential_duplicate_siblings"] = siblings
            item["has_potential_duplicate"] = len(siblings) > 0

        return classified, {}, overlay_map

    # -------------------------------------------------------------------------
    # Phase 0/6 Dynamic Coverage & Data Quality Audit
    # -------------------------------------------------------------------------

    def get_coverage_summary(self) -> Dict[str, Any]:
        classified, _, overlay_map = self._load_all_classified(include_latest_obs=True)
        total = len(classified)
        status_counts = Counter(m["coord_verification_status"] for m in classified)
        gran_counts = Counter(m["coordinate_granularity"] for m in classified)
        source_counts = Counter(m["source_name"] for m in classified)

        india_rows = [m for m in classified if m["country_iso2"] == "IN"]
        global_rows = [m for m in classified if m["country_iso2"] != "IN"]

        # Distinct state/district metrics
        state_stats: Dict[str, Dict[str, Any]] = {}
        for m in india_rows:
            st = m["canonical_state_normalized"] or m["admin_level_1"] or "Unknown"
            entry = state_stats.setdefault(
                st,
                {
                    "state": st,
                    "total_markets": 0,
                    "verified_point_count": 0,
                    "unverified_centroid_count": 0,
                    "candidate_count": 0,
                    "conflicted_count": 0,
                    "unlocated_count": 0,
                    "state_only_admin_links": 0,
                    "potential_duplicates": 0,
                },
            )
            entry["total_markets"] += 1
            st_code = m["coord_verification_status"]
            if st_code == "VERIFIED":
                entry["verified_point_count"] += 1
            elif st_code == "UNVERIFIED":
                entry["unverified_centroid_count"] += 1
            elif st_code == "CANDIDATE":
                entry["candidate_count"] += 1
            elif st_code == "CONFLICTED":
                entry["conflicted_count"] += 1
            else:
                entry["unlocated_count"] += 1
            if m["admin_area_level_code"] == "state_ut":
                entry["state_only_admin_links"] += 1
            if m["has_potential_duplicate"]:
                entry["potential_duplicates"] += 1

        # Freshness breakdown for overlay/existing timestamps
        latest_overlay_at = max((v.get("updated_at") or "" for v in overlay_map.values()), default="")
        with self._connect_market_ro() as conn:
            latest_obs_date = conn.execute(
                "SELECT MAX(arrival_date) FROM market_observations WHERE verification_status='verified_official'"
            ).fetchone()[0]
            obs_count = conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()[0]
            unmapped_count = conn.execute("SELECT COUNT(*) FROM unmapped_markets").fetchone()[0]

        same_dist_dups = len({tuple(sorted([m["market_id"], *m["potential_duplicate_siblings"]])) for m in classified if m["has_potential_duplicate"]})
        state_only_count = sum(1 for m in india_rows if m["admin_area_level_code"] == "state_ut")
        non_canonical_state_count = sum(1 for m in india_rows if m["state_spelling_non_canonical"])
        newly_verified_count = sum(
            1
            for m in classified
            if m["from_verification_overlay"] and m["coordinates_verified"]
        )

        verified_points = status_counts.get("VERIFIED", 0)
        pct_verified = round((verified_points / total) * 100.0, 2) if total > 0 else 0.0
        verified_india = sum(1 for m in india_rows if m["coordinates_verified"])
        pct_verified_india = round((verified_india / len(india_rows)) * 100.0, 2) if india_rows else 0.0
        pct_any_coords = round(((total - status_counts.get("UNLOCATED", 0)) / total) * 100.0, 2) if total > 0 else 0.0

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "metrics_source": "dynamic_sqlite_audit",
            "total_markets": total,
            "newly_verified_coordinates_count": newly_verified_count,
            "verified_point_count": verified_points,
            "verified_point_pct": pct_verified,
            "verified_india_coverage_pct": pct_verified_india,
            "candidate_count": status_counts.get("CANDIDATE", 0),
            "unverified_centroid_count": status_counts.get("UNVERIFIED", 0),
            "conflicted_count": status_counts.get("CONFLICTED", 0),
            "unlocated_count": status_counts.get("UNLOCATED", 0),
            "any_coordinate_coverage_pct": pct_any_coords,
            "granularity_breakdown": dict(gran_counts),
            "india_agmarknet_coverage": {
                "total_markets": len(india_rows),
                "verified_point_count": verified_india,
                "verified_india_coverage_pct": pct_verified_india,
                "unverified_centroid_count": sum(1 for m in india_rows if m["coord_verification_status"] == "UNVERIFIED"),
                "candidate_count": sum(1 for m in india_rows if m["coord_verification_status"] == "CANDIDATE"),
                "conflicted_count": sum(1 for m in india_rows if m["coord_verification_status"] == "CONFLICTED"),
                "unlocated_count": sum(1 for m in india_rows if m["coord_verification_status"] == "UNLOCATED"),
                "markets_with_observations": sum(1 for m in india_rows if m["observation_count"] > 0),
                "total_observations": int(obs_count),
                "latest_observation_date": str(latest_obs_date or ""),
                "unmapped_agmarknet_queue_count": int(unmapped_count),
            },
            "global_registry_coverage": {
                "total_seed_markets": len(global_rows),
                "countries": sorted({m["country_iso2"] for m in global_rows}),
                "verified_point_count": sum(1 for m in global_rows if m["coordinates_verified"]),
                "unverified_centroid_count": sum(1 for m in global_rows if m["coord_verification_status"] == "UNVERIFIED"),
                "note": "Non-India markets are structural worldLocations seed hubs with district/city centroid references and no live international market price feed.",
            },
            "source_breakdown": [
                {"source_name": k, "market_count": v}
                for k, v in sorted(source_counts.items(), key=lambda kv: (-kv[1], kv[0]))
            ],
            "freshness": {
                "latest_overlay_verification_at": latest_overlay_at or None,
                "latest_observed_market_date": str(latest_obs_date or ""),
                "baseline_market_db_protected": True,
            },
            "quality_issues_summary": {
                "same_district_duplicate_groups": same_dist_dups,
                "state_only_admin_links": state_only_count,
                "non_canonical_state_spellings": non_canonical_state_count,
                "centroid_only_unverified": status_counts.get("UNVERIFIED", 0),
                "unlocated_coordinates": status_counts.get("UNLOCATED", 0),
                "conflicted_evidence": status_counts.get("CONFLICTED", 0),
            },
            "state_breakdown": sorted(
                state_stats.values(),
                key=lambda s: (-s["total_markets"], s["state"]),
            ),
        }

    # -------------------------------------------------------------------------
    # Phase 4: Filtered Paginated Geospatial Markets & Provenance Details
    # -------------------------------------------------------------------------

    def query_verified_markets(
        self,
        *,
        country_iso2: Optional[str] = None,
        admin_level_1: Optional[str] = None,
        admin_level_2: Optional[str] = None,
        crop_id: Optional[str] = None,
        coord_status: Optional[str] = None,
        verified_only: bool = False,
        include_centroid_references: bool = False,
        search: Optional[str] = None,
        bbox: Optional[Tuple[float, float, float, float]] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        classified, _, _ = self._load_all_classified(include_latest_obs=True)

        allowed_market_ids_for_crop: Optional[set[str]] = None
        if crop_id and crop_id.strip():
            ctok = crop_id.strip().lower()
            with self._connect_market_ro() as conn:
                rows = conn.execute(
                    """
                    SELECT DISTINCT am.market_id
                    FROM agricultural_markets am
                    JOIN market_observations mo
                      ON mo.verification_status = 'verified_official'
                     AND (mo.canonical_crop_id = ? OR LOWER(mo.commodity) = ?)
                     AND (
                         mo.canonical_market_id = am.market_id
                         OR (
                             LOWER(mo.state) = LOWER(am.admin_level_1)
                             AND LOWER(mo.district) = LOWER(am.admin_level_2)
                             AND LOWER(mo.market) = LOWER(am.market_name)
                         )
                     )
                    """,
                    (ctok, ctok),
                ).fetchall()
                allowed_market_ids_for_crop = {str(r["market_id"]) for r in rows}

        filtered: List[Dict[str, Any]] = []
        iso_f = country_iso2.strip().upper() if country_iso2 else ""
        st_f = admin_level_1.strip().lower() if admin_level_1 else ""
        dt_f = admin_level_2.strip().lower() if admin_level_2 else ""
        q_f = search.strip().lower() if search else ""
        cs_f = coord_status.strip().upper() if coord_status else ""

        for m in classified:
            if iso_f and m["country_iso2"].upper() != iso_f:
                continue
            if st_f and st_f not in m["admin_level_1"].lower() and st_f not in m["canonical_state_normalized"].lower():
                continue
            if dt_f and dt_f not in m["admin_level_2"].lower() and dt_f not in m["canonical_district_normalized"].lower():
                continue
            if allowed_market_ids_for_crop is not None and m["market_id"] not in allowed_market_ids_for_crop:
                continue
            if verified_only and not m["coordinates_verified"]:
                continue
            if include_centroid_references and m["lat"] is None:
                continue
            if cs_f:
                if cs_f == "PIN_ELIGIBLE":
                    if not (m["coordinates_verified"] or (include_centroid_references and m["lat"] is not None)):
                        continue
                elif m["coord_verification_status"] != cs_f:
                    continue
            if q_f:
                hay = f"{m['market_name']} {m['admin_level_2']} {m['admin_level_1']} {m['canonical_state_normalized']}".lower()
                if q_f not in hay:
                    continue
            if bbox is not None:
                if m["lat"] is None or m["lng"] is None:
                    continue
                min_lng, min_lat, max_lng, max_lat = bbox
                if not (min_lng <= m["lng"] <= max_lng and min_lat <= m["lat"] <= max_lat):
                    continue
            filtered.append(m)

        # Prioritize VERIFIED point pins, then observations
        filtered.sort(
            key=lambda m: (
                0 if m["coordinates_verified"] else 1,
                -int(m["observation_count"]),
                m["market_name"],
            )
        )
        total = len(filtered)
        page = filtered[offset : offset + limit]
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "verified_only": verified_only,
            "verified_point_total": sum(1 for m in filtered if m["coordinates_verified"]),
            "items": page,
        }

    def get_market_provenance(self, market_id: str) -> Dict[str, Any]:
        classified, _, _ = self._load_all_classified(include_latest_obs=True)
        by_id = {m["market_id"]: m for m in classified}
        target = by_id.get(market_id)
        if target is None:
            raise LookupError(f"Canonical market '{market_id}' not found.")

        # Fetch latest verified prices per commodity at this market
        with self._connect_market_ro() as conn:
            obs_rows = conn.execute(
                """
                SELECT arrival_date, commodity, canonical_crop_id, variety, grade,
                       min_price, max_price, modal_price, price_unit, source_name
                FROM market_observations
                WHERE verification_status = 'verified_official'
                  AND (
                      canonical_market_id = ?
                      OR (LOWER(state) = LOWER(?) AND LOWER(district) = LOWER(?) AND LOWER(market) = LOWER(?))
                  )
                ORDER BY arrival_date DESC
                LIMIT 15
                """,
                (market_id, target["admin_level_1"], target["admin_level_2"], target["market_name"]),
            ).fetchall()
            latest_prices = [dict(r) for r in obs_rows]

            admin_row = conn.execute(
                "SELECT area_id, official_name, level_code, level_order, local_code, verification_status FROM admin_areas WHERE area_id = ?",
                (target["admin_area_id"],),
            ).fetchone()

        # Geographically comparable markets: Haversine ONLY when both have VERIFIED market_point coords
        comparable: List[Dict[str, Any]] = []
        if target["coordinates_verified"] and target["lat"] is not None and target["lng"] is not None:
            for other in classified:
                if other["market_id"] == market_id:
                    continue
                if not (other["coordinates_verified"] and other["lat"] is not None and other["lng"] is not None):
                    continue
                if other["country_iso2"] != target["country_iso2"]:
                    continue
                dist = haversine_km(target["lat"], target["lng"], other["lat"], other["lng"])
                comparable.append(
                    {
                        "market_id": other["market_id"],
                        "market_name": other["market_name"],
                        "admin_level_1": other["admin_level_1"],
                        "admin_level_2": other["admin_level_2"],
                        "distance_km": dist,
                        "distance_method": "HAVERSINE_STRAIGHT_LINE_VERIFIED_POINTS",
                        "latest_observation": other["latest_observation"],
                        "logistics_cost_inferred": False,
                    }
                )
            comparable.sort(key=lambda c: c["distance_km"])
            comparable = comparable[:10]

        duplicate_siblings = [
            {
                "market_id": sid,
                "market_name": by_id[sid]["market_name"],
                "admin_level_2": by_id[sid]["admin_level_2"],
                "coord_verification_status": by_id[sid]["coord_verification_status"],
            }
            for sid in target.get("potential_duplicate_siblings", [])
            if sid in by_id
        ]

        return {
            "market": target,
            "admin_area": dict(admin_row) if admin_row is not None else None,
            "recent_observations": latest_prices,
            "duplicate_candidates": duplicate_siblings,
            "geographically_comparable_markets": comparable,
            "distance_eligibility": {
                "eligible": bool(target["coordinates_verified"]),
                "reason": (
                    "Verified market-point coordinates present; Haversine straight-line comparison enabled for verified peers."
                    if target["coordinates_verified"]
                    else f"Distance calculation withheld: market status is '{target['coord_verification_status']}' ({target['coordinate_granularity']}), not VERIFIED market_point."
                ),
                "logistics_cost_inferred": False,
                "travel_time_inferred": False,
            },
        }

    def compare_two_markets_distance(self, origin_market_id: str, destination_market_id: str) -> Dict[str, Any]:
        classified, _, _ = self._load_all_classified(include_latest_obs=True)
        by_id = {m["market_id"]: m for m in classified}
        orig = by_id.get(origin_market_id)
        dest = by_id.get(destination_market_id)
        if orig is None:
            raise LookupError(f"Origin market '{origin_market_id}' not found.")
        if dest is None:
            raise LookupError(f"Destination market '{destination_market_id}' not found.")

        both_verified = bool(
            orig["coordinates_verified"]
            and dest["coordinates_verified"]
            and orig["lat"] is not None
            and orig["lng"] is not None
            and dest["lat"] is not None
            and dest["lng"] is not None
        )
        if both_verified:
            dist_km: Optional[float] = haversine_km(orig["lat"], orig["lng"], dest["lat"], dest["lng"])
            reason = "Both markets have VERIFIED point coordinates; straight-line Haversine geodesic distance computed."
        else:
            dist_km = None
            missing = []
            if not orig["coordinates_verified"]:
                missing.append(f"origin={orig['coord_verification_status']}({orig['coordinate_granularity']})")
            if not dest["coordinates_verified"]:
                missing.append(f"destination={dest['coord_verification_status']}({dest['coordinate_granularity']})")
            reason = f"Distance withheld because point verification is incomplete: {', '.join(missing)}."

        return {
            "origin_market_id": origin_market_id,
            "origin_market_name": orig["market_name"],
            "origin_status": orig["coord_verification_status"],
            "origin_granularity": orig["coordinate_granularity"],
            "destination_market_id": destination_market_id,
            "destination_market_name": dest["market_name"],
            "destination_status": dest["coord_verification_status"],
            "destination_granularity": dest["coordinate_granularity"],
            "eligible": both_verified,
            "distance_km": dist_km,
            "distance_method": "HAVERSINE_STRAIGHT_LINE" if both_verified else "WITHHELD_UNVERIFIED_COORDINATES",
            "reason": reason,
            "logistics_cost_inferred": False,
            "travel_time_inferred": False,
        }

    def list_quality_issues(
        self,
        *,
        issue_type: Optional[str] = None,
        state: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Dict[str, Any]:
        classified, _, _ = self._load_all_classified(include_latest_obs=False)
        issues: List[Dict[str, Any]] = []
        type_f = issue_type.strip().upper() if issue_type else ""
        st_f = state.strip().lower() if state else ""
        q_f = search.strip().lower() if search else ""

        for m in classified:
            detected: List[Tuple[str, str]] = []
            if m["coord_verification_status"] == "CONFLICTED":
                detected.append(("CONFLICTED_COORDS", m["conflict_notes"] or "Conflicting coordinate evidence flagged for review."))
            if m["coord_verification_status"] == "CANDIDATE":
                detected.append(("CANDIDATE_PENDING_REVIEW", "Candidate coordinate awaiting verification before pin promotion."))
            if m["has_potential_duplicate"]:
                detected.append(("DUPLICATE_NORMALIZED_NAME", f"Shares normalized name '{m['normalized_market_name']}' within {m['admin_level_2']}, {m['admin_level_1']} ({len(m['potential_duplicate_siblings'])} sibling(s))."))
            if m["admin_area_level_code"] == "state_ut":
                detected.append(("STATE_ONLY_ADMIN_LINK", f"Linked only to state unit ({m['admin_area_id']}) instead of LGD district unit for '{m['admin_level_2']}'."))
            if m["state_spelling_non_canonical"]:
                detected.append(("NON_CANONICAL_STATE_NAME", f"Raw state '{m['admin_level_1']}' normalizes to '{m['canonical_state_normalized']}'."))
            if m["coord_verification_status"] == "UNVERIFIED" and m["coordinate_granularity"] == "district_centroid":
                detected.append(("CENTROID_ONLY_COORDS", "Only district centroid coordinates present; excluded from VERIFIED market-point status."))
            if m["coord_verification_status"] == "UNLOCATED":
                detected.append(("UNLOCATED_COORDS", "No coordinate available; kept explicitly unlocated."))

            for code, detail in detected:
                if type_f and code != type_f:
                    continue
                if st_f and st_f not in m["admin_level_1"].lower() and st_f not in m["canonical_state_normalized"].lower():
                    continue
                if q_f and q_f not in f"{m['market_name']} {m['admin_level_2']} {m['admin_level_1']} {detail}".lower():
                    continue
                issues.append(
                    {
                        "market_id": m["market_id"],
                        "market_name": m["market_name"],
                        "country_iso2": m["country_iso2"],
                        "admin_level_1": m["admin_level_1"],
                        "admin_level_2": m["admin_level_2"],
                        "issue_type": code,
                        "coord_verification_status": m["coord_verification_status"],
                        "detail": detail,
                    }
                )

        total = len(issues)
        counts_by_type = Counter(i["issue_type"] for i in issues)
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "counts_by_type": dict(counts_by_type),
            "items": issues[offset : offset + limit],
        }

    # -------------------------------------------------------------------------
    # Phase 3: Controlled Enrichment Staging (Dry-Run -> Approve -> Rollback)
    # -------------------------------------------------------------------------

    def parse_csv_enrichment_rows(self, raw_csv_bytes: bytes) -> List[EnrichmentRowInput]:
        if len(raw_csv_bytes) > MAX_CSV_BYTES:
            raise ValueError(f"CSV upload exceeds maximum limit of {MAX_CSV_BYTES} bytes.")
        try:
            text = raw_csv_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Uploaded file must be valid UTF-8 CSV.") from exc
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValueError("CSV header row is missing.")
        norm_fields = {str(f or "").strip().lower() for f in reader.fieldnames if str(f or "").strip()}
        if not (norm_fields & {"market_id", "market_name"}):
            raise ValueError("CSV header must include a 'market_id' or 'market_name' column.")
        rows: List[EnrichmentRowInput] = []
        for idx, rec in enumerate(reader, start=1):
            if idx > MAX_BATCH_ROWS:
                raise ValueError(f"CSV row count exceeds maximum {MAX_BATCH_ROWS} rows per batch.")
            lat_raw = rec.get("lat") or rec.get("latitude")
            lng_raw = rec.get("lng") or rec.get("longitude")
            rows.append(
                EnrichmentRowInput(
                    market_id=str(rec.get("market_id") or ""),
                    market_name=str(rec.get("market_name") or ""),
                    state=str(rec.get("state") or rec.get("admin_level_1") or ""),
                    district=str(rec.get("district") or rec.get("admin_level_2") or ""),
                    country_iso2=str(rec.get("country_iso2") or "IN"),
                    lat=float(lat_raw) if lat_raw not in (None, "") else None,
                    lng=float(lng_raw) if lng_raw not in (None, "") else None,
                    coordinate_granularity=str(rec.get("coordinate_granularity") or "market_point"),
                    proposed_status=str(rec.get("proposed_status") or "CANDIDATE"),
                    source_reference=str(rec.get("source_reference") or ""),
                    confidence_classification=str(rec.get("confidence_classification") or "CANDIDATE_REVIEW"),
                    notes=str(rec.get("notes") or ""),
                )
            )
        if not rows:
            raise ValueError("Uploaded CSV contains no data rows.")
        return rows

    def _validate_point_against_boundaries(
        self,
        market_conn: sqlite3.Connection,
        *,
        country_iso2: str,
        admin_area_id: str,
        lat: float,
        lng: float,
    ) -> Optional[str]:
        """
        Check point plausibility against stored WGS84 boundaries when valid polygon exists.
        Returns a conflict reason string if the point clearly falls outside its country/state polygon,
        or None if valid / no boundary geometry stored.
        """
        # Try ADM1 state/province or ADM0 country polygon containment when available
        poly_row = market_conn.execute(
            """
            SELECT bg.bbox_json, bg.geojson_geometry, bg.feature_name
            FROM admin_areas aa
            JOIN boundary_geometries bg ON bg.area_id = aa.parent_area_id OR bg.area_id = aa.area_id
            WHERE aa.area_id = ? AND bg.is_valid = 1 AND bg.geojson_geometry IS NOT NULL
            ORDER BY bg.adm_level DESC
            LIMIT 1
            """,
            (admin_area_id,),
        ).fetchone()
        if poly_row is None:
            poly_row = market_conn.execute(
                """
                SELECT bbox_json, geojson_geometry, feature_name
                FROM boundary_geometries
                WHERE country_iso2 = ? AND adm_level = 'ADM0' AND is_valid = 1 AND geojson_geometry IS NOT NULL
                LIMIT 1
                """,
                (country_iso2,),
            ).fetchone()
        if poly_row is None:
            return None
        try:
            geom = json.loads(poly_row["geojson_geometry"])
            bbox = json.loads(poly_row["bbox_json"]) if poly_row["bbox_json"] else None
        except (TypeError, json.JSONDecodeError):
            return None
        if not point_in_geometry(lng, lat, geom, bbox=bbox):
            return f"Coordinates ({lat}, {lng}) fall outside stored boundary polygon '{poly_row['feature_name']}'."
        return None

    def stage_dry_run_batch(
        self,
        *,
        actor_user_id: str,
        req: EnrichmentDryRunRequest,
    ) -> Dict[str, Any]:
        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            return self.stage_dry_run_in_conn(conn, actor_user_id=actor_user_id, req=req)

    def stage_dry_run_in_conn(
        self,
        conn: sqlite3.Connection,
        *,
        actor_user_id: str,
        req: EnrichmentDryRunRequest,
    ) -> Dict[str, Any]:
        batch_id = f"geobatch_{uuid.uuid4().hex[:14]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        overlay_map = self._load_overlay_map_in_conn(conn)

        with self._connect_market_ro() as mconn:
            all_mkts = mconn.execute("SELECT * FROM agricultural_markets").fetchall()
            by_id = {str(r["market_id"]): dict(r) for r in all_mkts}
            by_exact_tuple: Dict[Tuple[str, str, str, str], List[str]] = defaultdict(list)
            for r in all_mkts:
                k = (
                    str(r["country_iso2"] or "").upper(),
                    normalize_state_token(str(r["admin_level_1"] or "")),
                    normalize_district_token(
                        normalize_state_token(str(r["admin_level_1"] or "")),
                        str(r["admin_level_2"] or ""),
                    ),
                    normalize_geo_token(str(r["market_name"] or "")),
                )
                by_exact_tuple[k].append(str(r["market_id"]))

            staged_rows: List[Dict[str, Any]] = []
            seen_markets: set[str] = set()
            counts = Counter()

            for idx, item in enumerate(req.rows, start=1):
                resolved_id = item.market_id.strip()
                reason = ""
                if resolved_id and resolved_id not in by_id:
                    counts["REJECTED_INVALID"] += 1
                    staged_rows.append(
                        self._make_staged_row(
                            batch_id, idx, "", item, None, None, "UNLOCATED", "none",
                            "REJECTED_INVALID", f"Unknown canonical market_id '{resolved_id}'.", None, now_iso,
                        )
                    )
                    continue

                if not resolved_id:
                    # Only allow exact unambiguous match on (country, state, district, market_name); never infer from name alone!
                    st_n = normalize_state_token(item.state)
                    dt_n = normalize_district_token(st_n, item.district)
                    mk_n = normalize_geo_token(item.market_name)
                    if not (st_n and dt_n and mk_n):
                        counts["REJECTED_INVALID"] += 1
                        staged_rows.append(
                            self._make_staged_row(
                                batch_id, idx, "", item, None, None, "UNLOCATED", "none",
                                "REJECTED_INVALID",
                                "Cannot infer market without canonical market_id or complete (state, district, market_name).",
                                None, now_iso,
                            )
                        )
                        continue
                    matches = by_exact_tuple.get((item.country_iso2, st_n, dt_n, mk_n), [])
                    if len(matches) != 1:
                        counts["REJECTED_INVALID"] += 1
                        staged_rows.append(
                            self._make_staged_row(
                                batch_id, idx, "", item, None, None, "UNLOCATED", "none",
                                "REJECTED_INVALID",
                                f"Name resolution matched {len(matches)} canonical markets; exact market_id required.",
                                None, now_iso,
                            )
                        )
                        continue
                    resolved_id = matches[0]

                if resolved_id in seen_markets:
                    counts["DUPLICATE_IN_BATCH"] += 1
                    staged_rows.append(
                        self._make_staged_row(
                            batch_id, idx, resolved_id, item, item.lat, item.lng, "CANDIDATE",
                            item.coordinate_granularity, "DUPLICATE_IN_BATCH",
                            f"Duplicate market_id '{resolved_id}' inside same batch.",
                            overlay_map.get(resolved_id), now_iso,
                        )
                    )
                    continue
                seen_markets.add(resolved_id)

                base_row = by_id[resolved_id]
                prev_overlay = overlay_map.get(resolved_id)

                # Validate coordinates unless marking UNLOCATED
                if item.proposed_status == "UNLOCATED":
                    eff_lat, eff_lng = None, None
                    eff_gran = "none"
                    eff_status = "UNLOCATED"
                else:
                    try:
                        eff_lat, eff_lng = validate_wgs84_coordinate(item.lat, item.lng)
                    except ValueError as exc:
                        counts["REJECTED_INVALID"] += 1
                        staged_rows.append(
                            self._make_staged_row(
                                batch_id, idx, resolved_id, item, item.lat, item.lng,
                                "UNLOCATED", "none", "REJECTED_INVALID", str(exc), prev_overlay, now_iso,
                            )
                        )
                        continue

                    eff_gran = item.coordinate_granularity
                    eff_status = item.proposed_status

                    # Never promote district/state centroids to VERIFIED market points
                    if eff_gran != "market_point" and eff_status == "VERIFIED":
                        eff_status = "UNVERIFIED"
                        reason = "Centroids cannot receive VERIFIED market-point status; downgraded to UNVERIFIED."

                    # Require source reference for VERIFIED submissions
                    if eff_status == "VERIFIED" and not (item.source_reference or req.source_reference):
                        eff_status = "CANDIDATE"
                        reason = "Missing source_reference; held as CANDIDATE instead of VERIFIED."

                    # Boundary containment check
                    bound_err = self._validate_point_against_boundaries(
                        mconn,
                        country_iso2=str(base_row["country_iso2"]),
                        admin_area_id=str(base_row["admin_area_id"]),
                        lat=eff_lat,
                        lng=eff_lng,
                    )
                    if bound_err:
                        counts["CONFLICT_HOLD"] += 1
                        staged_rows.append(
                            self._make_staged_row(
                                batch_id, idx, resolved_id, item, eff_lat, eff_lng,
                                "CONFLICTED", eff_gran, "CONFLICT_HOLD", bound_err, prev_overlay, now_iso,
                            )
                        )
                        continue

                # Strength & conflict comparison vs existing record
                if prev_overlay is not None:
                    prev_strength = EVIDENCE_STRENGTH.get(prev_overlay["verification_status"], 0)
                    new_strength = EVIDENCE_STRENGTH.get(eff_status, 0)
                    if (
                        eff_lat is not None
                        and prev_overlay.get("lat") is not None
                        and prev_overlay.get("lng") is not None
                    ):
                        sep_km = haversine_km(eff_lat, eff_lng, float(prev_overlay["lat"]), float(prev_overlay["lng"]))
                        if sep_km > CONFLICT_DISTANCE_KM and new_strength >= EVIDENCE_STRENGTH["CANDIDATE"]:
                            counts["CONFLICT_HOLD"] += 1
                            staged_rows.append(
                                self._make_staged_row(
                                    batch_id, idx, resolved_id, item, eff_lat, eff_lng,
                                    "CONFLICTED", eff_gran, "CONFLICT_HOLD",
                                    f"Diverges by {sep_km} km from existing {prev_overlay['verification_status']} coordinates.",
                                    prev_overlay, now_iso,
                                )
                            )
                            continue
                        if new_strength < prev_strength:
                            counts["SKIPPED_WEAKER_THAN_EXISTING"] += 1
                            staged_rows.append(
                                self._make_staged_row(
                                    batch_id, idx, resolved_id, item, eff_lat, eff_lng,
                                    eff_status, eff_gran, "SKIPPED_WEAKER_THAN_EXISTING",
                                    f"Skipped: existing record status '{prev_overlay['verification_status']}' is stronger than '{eff_status}'.",
                                    prev_overlay, now_iso,
                                )
                            )
                            continue
                        if (
                            prev_overlay["verification_status"] == "VERIFIED"
                            and prev_overlay.get("coordinate_granularity") == "market_point"
                            and sep_km <= 0.05
                        ):
                            counts["SKIPPED_ALREADY_VERIFIED"] += 1
                            staged_rows.append(
                                self._make_staged_row(
                                    batch_id, idx, resolved_id, item, eff_lat, eff_lng,
                                    eff_status, eff_gran, "SKIPPED_ALREADY_VERIFIED",
                                    f"Preserved existing verified coordinate from batch '{prev_overlay.get('batch_id')}' ({prev_overlay.get('source_name')}).",
                                    prev_overlay, now_iso,
                                )
                            )
                            continue
                    elif new_strength < prev_strength:
                        counts["SKIPPED_WEAKER_THAN_EXISTING"] += 1
                        staged_rows.append(
                            self._make_staged_row(
                                batch_id, idx, resolved_id, item, eff_lat, eff_lng,
                                eff_status, eff_gran, "SKIPPED_WEAKER_THAN_EXISTING",
                                f"Skipped: existing record status '{prev_overlay['verification_status']}' is stronger than '{eff_status}'.",
                                prev_overlay, now_iso,
                            )
                        )
                        continue

                disp = "PROPOSED_VERIFIED" if eff_status == "VERIFIED" else (
                    "PROPOSED_CANDIDATE" if eff_status == "CANDIDATE" else f"PROPOSED_{eff_status}"
                )
                counts[disp] += 1
                staged_rows.append(
                    self._make_staged_row(
                        batch_id, idx, resolved_id, item, eff_lat, eff_lng,
                        eff_status, eff_gran, disp,
                        reason or "Validated in dry-run staging; awaiting explicit admin approval.",
                        prev_overlay, now_iso,
                    )
                )

        conn.execute(
            """
            INSERT INTO geo_enrichment_batches (
                id, actor_user_id, source_name, source_reference, verification_method,
                status, counts_json, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, 'DRY_RUN', ?, ?, ?)
            """,
            (
                batch_id,
                actor_user_id,
                req.source_name,
                req.source_reference,
                req.verification_method,
                json.dumps(dict(counts)),
                req.notes,
                now_iso,
            ),
        )
        for s in staged_rows:
            conn.execute(
                """
                INSERT INTO geo_enrichment_staged_items (
                    id, batch_id, row_number, market_id, submitted_name, submitted_state,
                    submitted_district, proposed_lat, proposed_lng, proposed_status,
                    proposed_granularity, confidence_classification, stage_disposition,
                    validation_reason, previous_record_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    s["id"], batch_id, s["row_number"], s["market_id"], s["submitted_name"],
                    s["submitted_state"], s["submitted_district"], s["proposed_lat"], s["proposed_lng"],
                    s["proposed_status"], s["proposed_granularity"], s["confidence_classification"],
                    s["stage_disposition"], s["validation_reason"],
                    json.dumps(s["previous_record"]) if s["previous_record"] is not None else None,
                    now_iso,
                ),
            )

        return self.get_batch_in_conn(conn, batch_id)

    def _make_staged_row(
        self,
        batch_id: str,
        row_num: int,
        market_id: str,
        item: EnrichmentRowInput,
        lat: Optional[float],
        lng: Optional[float],
        status: str,
        granularity: str,
        disposition: str,
        reason: str,
        prev_record: Optional[Dict[str, Any]],
        now_iso: str,
    ) -> Dict[str, Any]:
        return {
            "id": f"geoitem_{uuid.uuid4().hex[:14]}",
            "batch_id": batch_id,
            "row_number": row_num,
            "market_id": market_id,
            "submitted_name": item.market_name,
            "submitted_state": item.state,
            "submitted_district": item.district,
            "proposed_lat": lat,
            "proposed_lng": lng,
            "proposed_status": status,
            "proposed_granularity": granularity,
            "confidence_classification": (
                "HIGH_AUTHORITATIVE"
                if status == "VERIFIED"
                else ("CONFLICTING_EVIDENCE" if status == "CONFLICTED" else item.confidence_classification)
            ),
            "stage_disposition": disposition,
            "validation_reason": reason,
            "previous_record": prev_record,
            "created_at": now_iso,
        }

    def list_batches(self, *, limit: int = 25) -> List[Dict[str, Any]]:
        with self.app_db.connect(write=False) as conn:
            rows = conn.execute(
                "SELECT * FROM geo_enrichment_batches ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["counts"] = json.loads(d.pop("counts_json", "{}") or "{}")
            out.append(d)
        return out

    def get_batch_in_conn(self, conn: sqlite3.Connection, batch_id: str) -> Dict[str, Any]:
        b = conn.execute("SELECT * FROM geo_enrichment_batches WHERE id = ?", (batch_id,)).fetchone()
        if b is None:
            raise LookupError(f"Enrichment batch '{batch_id}' not found.")
        items = conn.execute(
            "SELECT * FROM geo_enrichment_staged_items WHERE batch_id = ? ORDER BY row_number ASC",
            (batch_id,),
        ).fetchall()
        batch_dict = dict(b)
        batch_dict["counts"] = json.loads(batch_dict.pop("counts_json", "{}") or "{}")
        staged = []
        for it in items:
            sd = dict(it)
            prev_raw = sd.pop("previous_record_json", None)
            sd["previous_record"] = json.loads(prev_raw) if prev_raw else None
            staged.append(sd)
        batch_dict["items"] = staged
        return batch_dict

    def get_batch(self, batch_id: str) -> Dict[str, Any]:
        with self.app_db.connect(write=False) as conn:
            return self.get_batch_in_conn(conn, batch_id)

    def approve_batch(self, batch_id: str, *, admin_user_id: str, notes: str = "") -> Dict[str, Any]:
        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            return self.approve_batch_in_conn(conn, batch_id, admin_user_id=admin_user_id, notes=notes)

    def approve_batch_in_conn(
        self,
        conn: sqlite3.Connection,
        batch_id: str,
        *,
        admin_user_id: str,
        notes: str = "",
    ) -> Dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        batch = conn.execute("SELECT * FROM geo_enrichment_batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise LookupError(f"Enrichment batch '{batch_id}' not found.")
        if batch["status"] != "DRY_RUN":
            raise ValueError(f"Batch '{batch_id}' is in status '{batch['status']}' and cannot be approved.")

        items = conn.execute(
            "SELECT * FROM geo_enrichment_staged_items WHERE batch_id = ? ORDER BY row_number ASC",
            (batch_id,),
        ).fetchall()

        applied_count = 0
        conflict_count = 0
        for it in items:
            disp = str(it["stage_disposition"])
            mid = str(it["market_id"])
            if not mid:
                continue
            if disp.startswith("PROPOSED_"):
                status = str(it["proposed_status"])
                strength = EVIDENCE_STRENGTH.get(status, 0)
                src_ref = str(batch["source_reference"] or "")
                conn.execute(
                    """
                    INSERT INTO market_coordinate_verifications (
                        market_id, lat, lng, source_name, source_reference,
                        verification_method, verified_at, verification_status,
                        confidence_classification, coordinate_granularity, evidence_strength,
                        candidate_coords_json, conflict_notes, approved_by_user_id, batch_id, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(market_id) DO UPDATE SET
                        lat = excluded.lat,
                        lng = excluded.lng,
                        source_name = excluded.source_name,
                        source_reference = excluded.source_reference,
                        verification_method = excluded.verification_method,
                        verified_at = excluded.verified_at,
                        verification_status = excluded.verification_status,
                        confidence_classification = excluded.confidence_classification,
                        coordinate_granularity = excluded.coordinate_granularity,
                        evidence_strength = excluded.evidence_strength,
                        candidate_coords_json = excluded.candidate_coords_json,
                        conflict_notes = excluded.conflict_notes,
                        approved_by_user_id = excluded.approved_by_user_id,
                        batch_id = excluded.batch_id,
                        updated_at = excluded.updated_at
                    """,
                    (
                        mid,
                        it["proposed_lat"],
                        it["proposed_lng"],
                        str(batch["source_name"]),
                        src_ref,
                        str(batch["verification_method"]),
                        now_iso,
                        status,
                        str(it["confidence_classification"]),
                        str(it["proposed_granularity"]),
                        strength,
                        "[]",
                        "",
                        admin_user_id,
                        batch_id,
                        now_iso,
                    ),
                )
                conn.execute(
                    "UPDATE geo_enrichment_staged_items SET stage_disposition = 'APPLIED' WHERE id = ?",
                    (it["id"],),
                )
                applied_count += 1
            elif disp == "CONFLICT_HOLD":
                # Record conflicting candidate without overwriting existing coords as verified
                existing = conn.execute(
                    "SELECT * FROM market_coordinate_verifications WHERE market_id = ?",
                    (mid,),
                ).fetchone()
                cand_entry = {
                    "lat": it["proposed_lat"],
                    "lng": it["proposed_lng"],
                    "source_name": str(batch["source_name"]),
                    "reason": str(it["validation_reason"]),
                    "batch_id": batch_id,
                }
                if existing is None:
                    conn.execute(
                        """
                        INSERT INTO market_coordinate_verifications (
                            market_id, lat, lng, source_name, source_reference,
                            verification_method, verified_at, verification_status,
                            confidence_classification, coordinate_granularity, evidence_strength,
                            candidate_coords_json, conflict_notes, approved_by_user_id, batch_id, updated_at
                        ) VALUES (?, NULL, NULL, ?, ?, ?, ?, 'CONFLICTED', 'CONFLICTING_EVIDENCE', 'none', 20, ?, ?, ?, ?, ?)
                        """,
                        (
                            mid,
                            str(batch["source_name"]),
                            str(batch["source_reference"] or ""),
                            str(batch["verification_method"]),
                            now_iso,
                            json.dumps([cand_entry]),
                            str(it["validation_reason"]),
                            admin_user_id,
                            batch_id,
                            now_iso,
                        ),
                    )
                else:
                    cands = json.loads(existing["candidate_coords_json"] or "[]")
                    cands.append(cand_entry)
                    if str(existing["verification_status"]) == "VERIFIED":
                        # Never downgrade already-VERIFIED baseline provenance; log competing candidate only
                        conn.execute(
                            """
                            UPDATE market_coordinate_verifications
                            SET candidate_coords_json = ?,
                                conflict_notes = ?,
                                updated_at = ?
                            WHERE market_id = ?
                            """,
                            (json.dumps(cands), str(it["validation_reason"]), now_iso, mid),
                        )
                    else:
                        conn.execute(
                            """
                            UPDATE market_coordinate_verifications
                            SET verification_status = 'CONFLICTED',
                                confidence_classification = 'CONFLICTING_EVIDENCE',
                                candidate_coords_json = ?,
                                conflict_notes = ?,
                                updated_at = ?
                            WHERE market_id = ?
                            """,
                            (json.dumps(cands), str(it["validation_reason"]), now_iso, mid),
                        )
                conflict_count += 1

        updated_counts = json.loads(batch["counts_json"] or "{}")
        updated_counts["APPLIED"] = applied_count
        updated_counts["CONFLICTED_RECORDED"] = conflict_count
        conn.execute(
            """
            UPDATE geo_enrichment_batches
            SET status = 'APPROVED',
                approved_at = ?,
                approved_by_user_id = ?,
                counts_json = ?,
                notes = CASE WHEN ? != '' THEN ? ELSE notes END
            WHERE id = ?
            """,
            (now_iso, admin_user_id, json.dumps(updated_counts), notes, notes, batch_id),
        )
        return self.get_batch_in_conn(conn, batch_id)

    def rollback_batch(self, batch_id: str, *, admin_user_id: str, notes: str = "") -> Dict[str, Any]:
        with self.app_db._write_lock, self.app_db.connect(write=True) as conn:
            return self.rollback_batch_in_conn(conn, batch_id, admin_user_id=admin_user_id, notes=notes)

    def rollback_batch_in_conn(
        self,
        conn: sqlite3.Connection,
        batch_id: str,
        *,
        admin_user_id: str,
        notes: str = "",
    ) -> Dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        batch = conn.execute("SELECT * FROM geo_enrichment_batches WHERE id = ?", (batch_id,)).fetchone()
        if batch is None:
            raise LookupError(f"Enrichment batch '{batch_id}' not found.")
        if batch["status"] != "APPROVED":
            raise ValueError(f"Only APPROVED batches can be rolled back (current status: '{batch['status']}').")

        items = conn.execute(
            "SELECT * FROM geo_enrichment_staged_items WHERE batch_id = ? ORDER BY row_number DESC",
            (batch_id,),
        ).fetchall()

        restored = 0
        for it in items:
            mid = str(it["market_id"])
            if not mid:
                continue
            if it["stage_disposition"] not in ("APPLIED", "CONFLICT_HOLD"):
                continue
            prev_raw = it["previous_record_json"]
            if prev_raw:
                prev = json.loads(prev_raw)
                conn.execute(
                    """
                    INSERT INTO market_coordinate_verifications (
                        market_id, lat, lng, source_name, source_reference,
                        verification_method, verified_at, verification_status,
                        confidence_classification, coordinate_granularity, evidence_strength,
                        candidate_coords_json, conflict_notes, approved_by_user_id, batch_id, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(market_id) DO UPDATE SET
                        lat = excluded.lat,
                        lng = excluded.lng,
                        source_name = excluded.source_name,
                        source_reference = excluded.source_reference,
                        verification_method = excluded.verification_method,
                        verified_at = excluded.verified_at,
                        verification_status = excluded.verification_status,
                        confidence_classification = excluded.confidence_classification,
                        coordinate_granularity = excluded.coordinate_granularity,
                        evidence_strength = excluded.evidence_strength,
                        candidate_coords_json = excluded.candidate_coords_json,
                        conflict_notes = excluded.conflict_notes,
                        approved_by_user_id = excluded.approved_by_user_id,
                        batch_id = excluded.batch_id,
                        updated_at = excluded.updated_at
                    """,
                    (
                        mid,
                        prev["lat"],
                        prev["lng"],
                        prev["source_name"],
                        prev.get("source_reference", ""),
                        prev["verification_method"],
                        prev["verified_at"],
                        prev["verification_status"],
                        prev["confidence_classification"],
                        prev["coordinate_granularity"],
                        prev.get("evidence_strength", 0),
                        json.dumps(prev.get("candidate_coords", [])),
                        prev.get("conflict_notes", ""),
                        prev.get("approved_by_user_id"),
                        prev.get("batch_id"),
                        now_iso,
                    ),
                )
            else:
                conn.execute(
                    "DELETE FROM market_coordinate_verifications WHERE market_id = ?",
                    (mid,),
                )
            conn.execute(
                "UPDATE geo_enrichment_staged_items SET stage_disposition = 'ROLLED_BACK' WHERE id = ?",
                (it["id"],),
            )
            restored += 1

        updated_counts = json.loads(batch["counts_json"] or "{}")
        updated_counts["ROLLED_BACK"] = restored
        conn.execute(
            """
            UPDATE geo_enrichment_batches
            SET status = 'ROLLED_BACK',
                rolled_back_at = ?,
                rolled_back_by_user_id = ?,
                counts_json = ?,
                notes = CASE WHEN ? != '' THEN ? ELSE notes END
            WHERE id = ?
            """,
            (now_iso, admin_user_id, json.dumps(updated_counts), notes, notes, batch_id),
        )
        return self.get_batch_in_conn(conn, batch_id)
