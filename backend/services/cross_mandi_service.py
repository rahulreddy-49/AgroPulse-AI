"""
P1.1 Real Cross-Mandi Market Intelligence Service.

Transforms verified SQLite AGMARKNET market observations into comparable multi-mandi
price spreads, evidence-backed opportunity candidates, and historical trend curves.

Strict integrity rules:
- Read-only SQLite access (`?mode=ro`); never manufactures synthetic prices.
- Never silently combines incompatible varieties, grades, or unsupported price units.
- Excludes unverified market coordinates from distance calculations (`distance_km = None`).
- Separates observed price differences from net profit ("Further cost verification required").
"""

from __future__ import annotations

from datetime import date, timedelta
import math
from pathlib import Path
import sqlite3
import statistics
from typing import Any, Dict, List, Optional, Sequence, Tuple

from services.crop_registry import CropRegistry, crop_registry, normalize_crop_token
from services.market_repository import get_market_db_path


CANONICAL_TARGET_UNIT = "INR/quintal"

# Only explicit, dimensionally valid Indian wholesale mass-price conversions are allowed.
SUPPORTED_UNIT_TO_QUINTAL_FACTOR: Dict[str, float] = {
    "inr/quintal": 1.0,
    "rs/quintal": 1.0,
    "inr/qtl": 1.0,
    "rs/qtl": 1.0,
    "inr/kg": 100.0,
    "rs/kg": 100.0,
    "inr/ton": 0.1,
    "rs/ton": 0.1,
    "inr/tonne": 0.1,
    "rs/tonne": 0.1,
    "inr/mt": 0.1,
}

MAX_DATE_RANGE_DAYS = 1825
DEFAULT_FRESHNESS_DAYS = 30
DEFAULT_MAX_PAIR_GAP_DAYS = 14


def normalize_unit_key(raw_unit: Optional[str]) -> str:
    return (raw_unit or "").strip().lower().replace(" ", "")


def unit_conversion_factor(raw_unit: Optional[str]) -> Optional[float]:
    return SUPPORTED_UNIT_TO_QUINTAL_FACTOR.get(normalize_unit_key(raw_unit))


def parse_iso_date(raw: Optional[str], field_name: str) -> Optional[date]:
    if raw is None or not str(raw).strip():
        return None
    text = str(raw).strip()
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name} date {text!r}; expected YYYY-MM-DD.") from exc


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    earth_radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )
    return round(2.0 * earth_radius_km * math.atan2(math.sqrt(a), math.sqrt(1.0 - a)), 1)


def classify_freshness(days_old: int) -> str:
    if days_old <= 7:
        return "FRESH"
    if days_old <= 30:
        return "RECENT"
    return "STALE"


def _make_market_key(state: str, district: str, market: str, canonical_market_id: Optional[str]) -> str:
    if canonical_market_id and canonical_market_id.strip():
        return canonical_market_id.strip()
    return f"{state.strip()}|{district.strip()}|{market.strip()}"


class CrossMandiIntelligenceService:
    """SQL-backed cross-mandi comparison, spread analytics, and opportunity intelligence."""

    def __init__(
        self,
        db_path: Optional[Path] = None,
        registry: Optional[CropRegistry] = None,
    ):
        self.db_path = Path(db_path) if db_path else get_market_db_path()
        self.registry = registry or crop_registry

    def _connect_ro(self) -> sqlite3.Connection:
        resolved = Path(self.db_path).resolve()
        if not resolved.exists() or not resolved.is_file():
            raise FileNotFoundError(f"Market database not found: {resolved}")
        conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000;")
        conn.execute("PRAGMA query_only = ON;")
        return conn

    def _resolve_commodity_filter(self, crop_query: str) -> Dict[str, Any]:
        cleaned = (crop_query or "").strip()
        if not cleaned or len(cleaned) > 120:
            raise ValueError("Parameter 'crop' must be between 1 and 120 characters.")

        canonical = self.registry.get_crop(cleaned) or self.registry.resolve_crop(cleaned)
        if canonical is not None:
            return {
                "resolved_crop_id": canonical.crop_id,
                "display_crop": canonical.display_name,
                "sql_clause": "o.canonical_crop_id = ?",
                "sql_params": [canonical.crop_id],
                "matching_rule": (
                    f"Resolved via canonical crop registry ({canonical.crop_id}: {canonical.display_name}); "
                    "variety and grade matched conservatively without cross-grade merging."
                ),
            }

        res = self.registry.resolve_agmarknet_commodity(cleaned)
        if res.get("crop") is not None:
            c = res["crop"]
            return {
                "resolved_crop_id": c.crop_id,
                "display_crop": c.display_name,
                "sql_clause": "o.canonical_crop_id = ?",
                "sql_params": [c.crop_id],
                "matching_rule": (
                    f"Resolved via AGMARKNET alias registry ({c.crop_id}: {c.display_name}); "
                    "variety and grade matched conservatively."
                ),
            }

        norm = normalize_crop_token(cleaned)
        return {
            "resolved_crop_id": None,
            "display_crop": cleaned,
            "sql_clause": "LOWER(TRIM(o.commodity)) = ?",
            "sql_params": [norm],
            "matching_rule": (
                f"Matched exact normalized commodity label ({cleaned}); "
                "no fuzzy substitution across unmapped commodities."
            ),
        }

    def list_comparable_commodities(
        self,
        *,
        search: Optional[str] = None,
        min_markets: int = 2,
        limit: int = 60,
    ) -> dict:
        if min_markets < 1 or min_markets > 50:
            raise ValueError("min_markets must be between 1 and 50.")
        if limit < 1 or limit > 200:
            raise ValueError("limit must be between 1 and 200.")

        with self._connect_ro() as conn:
            bounds = conn.execute(
                "SELECT MIN(arrival_date) AS min_d, MAX(arrival_date) AS max_d FROM market_observations"
            ).fetchone()
            rows = conn.execute(
                """
                SELECT
                    o.canonical_crop_id,
                    COUNT(*) AS observation_count,
                    COUNT(DISTINCT COALESCE(NULLIF(TRIM(o.canonical_market_id), ''), o.state || '|' || o.district || '|' || o.market)) AS distinct_markets,
                    COUNT(DISTINCT o.state) AS distinct_states,
                    COUNT(DISTINCT o.variety || '||' || o.grade) AS variety_grade_count,
                    MIN(o.arrival_date) AS earliest_date,
                    MAX(o.arrival_date) AS latest_date
                FROM market_observations o
                WHERE o.canonical_crop_id IS NOT NULL
                  AND TRIM(o.canonical_crop_id) != ''
                  AND o.modal_price IS NOT NULL
                  AND o.modal_price > 0
                  AND o.min_price > 0
                  AND o.max_price >= o.modal_price
                GROUP BY o.canonical_crop_id
                HAVING distinct_markets >= ?
                ORDER BY distinct_markets DESC, observation_count DESC
                """,
                (min_markets,),
            ).fetchall()

        q = (search or "").strip().lower()
        items: List[dict] = []
        for r in rows:
            cid = r["canonical_crop_id"]
            crop_meta = self.registry.get_crop(cid)
            display_name = crop_meta.display_name if crop_meta else cid.replace("_", " ").title()
            category = crop_meta.category if crop_meta else "agricultural_commodity"
            if q and q not in cid.lower() and q not in display_name.lower():
                continue
            items.append(
                {
                    "canonical_crop_id": cid,
                    "display_name": display_name,
                    "category": category,
                    "observation_count": int(r["observation_count"]),
                    "distinct_markets": int(r["distinct_markets"]),
                    "distinct_states": int(r["distinct_states"]),
                    "variety_grade_count": int(r["variety_grade_count"]),
                    "earliest_date": r["earliest_date"],
                    "latest_date": r["latest_date"],
                }
            )

        return {
            "total": len(items),
            "dataset_earliest_date": bounds["min_d"] if bounds else None,
            "dataset_latest_date": bounds["max_d"] if bounds else None,
            "coverage_scope": "India-focused AGMARKNET wholesale market observations (not globally complete)",
            "items": items[:limit],
        }

    def compare_markets(
        self,
        *,
        crop: str,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        state: Optional[str] = None,
        district: Optional[str] = None,
        market: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        freshness_days: int = DEFAULT_FRESHNESS_DAYS,
        max_pair_date_gap_days: int = DEFAULT_MAX_PAIR_GAP_DAYS,
        limit_markets: int = 40,
        limit_opportunities: int = 25,
    ) -> dict:
        if freshness_days < 1 or freshness_days > MAX_DATE_RANGE_DAYS:
            raise ValueError(f"freshness_days must be between 1 and {MAX_DATE_RANGE_DAYS}.")
        if max_pair_date_gap_days < 0 or max_pair_date_gap_days > 90:
            raise ValueError("max_pair_date_gap_days must be between 0 and 90.")
        if limit_markets < 2 or limit_markets > 100:
            raise ValueError("limit_markets must be between 2 and 100.")
        if limit_opportunities < 1 or limit_opportunities > 50:
            raise ValueError("limit_opportunities must be between 1 and 50.")

        parsed_from = parse_iso_date(date_from, "date_from")
        parsed_to = parse_iso_date(date_to, "date_to")
        if parsed_from and parsed_to:
            if parsed_from > parsed_to:
                raise ValueError("date_from must be on or before date_to.")
            if (parsed_to - parsed_from).days > MAX_DATE_RANGE_DAYS:
                raise ValueError(f"Date range cannot exceed {MAX_DATE_RANGE_DAYS} days.")

        commodity_meta = self._resolve_commodity_filter(crop)
        norm_state = (state or "").strip() or None
        norm_district = (district or "").strip() or None
        norm_market = (market or "").strip() or None
        norm_variety = variety.strip() if variety is not None and variety.strip() else None
        norm_grade = grade.strip() if grade is not None and grade.strip() else None

        with self._connect_ro() as conn:
            bounds = conn.execute(
                "SELECT MIN(arrival_date) AS min_d, MAX(arrival_date) AS max_d FROM market_observations"
            ).fetchone()
            dataset_earliest = bounds["min_d"] if bounds else None
            dataset_latest = bounds["max_d"] if bounds else None

            anchor_date_obj = parsed_to or (date.fromisoformat(dataset_latest) if dataset_latest else date.today())
            effective_to = anchor_date_obj.isoformat()
            if parsed_from is not None:
                effective_from = parsed_from.isoformat()
            else:
                effective_from = (anchor_date_obj - timedelta(days=freshness_days)).isoformat()

            base_where: List[str] = [commodity_meta["sql_clause"]]
            base_params: List[Any] = list(commodity_meta["sql_params"])
            if norm_state:
                base_where.append("LOWER(TRIM(o.state)) = LOWER(?)")
                base_params.append(norm_state)
            if norm_district:
                base_where.append("LOWER(TRIM(o.district)) = LOWER(?)")
                base_params.append(norm_district)
            if norm_market:
                base_where.append("LOWER(TRIM(o.market)) LIKE LOWER(?)")
                base_params.append(f"%{norm_market}%")

            base_where_sql = " AND ".join(base_where)

            # Audit invalid prices and unit distribution across the commodity filter inside the active window
            quality_row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_raw,
                    SUM(CASE WHEN o.modal_price IS NULL OR o.modal_price <= 0 OR o.min_price IS NULL OR o.min_price <= 0 OR o.max_price IS NULL OR o.max_price < o.modal_price OR o.modal_price < o.min_price THEN 1 ELSE 0 END) AS bad_price_rows,
                    MAX(o.arrival_date) AS all_time_latest_date,
                    MIN(o.arrival_date) AS all_time_earliest_date
                FROM market_observations o
                WHERE {base_where_sql}
                """,
                base_params,
            ).fetchone()

            total_raw = int(quality_row["total_raw"] or 0) if quality_row else 0
            bad_price_rows = int(quality_row["bad_price_rows"] or 0) if quality_row else 0
            all_time_latest = quality_row["all_time_latest_date"] if quality_row else None

            if total_raw == 0:
                return self._build_empty_response(
                    status="NO_MATCH",
                    reason=f"No verified observations found for commodity {commodity_meta['display_crop']!r} with the selected filters.",
                    crop=crop,
                    commodity_meta=commodity_meta,
                    norm_variety=norm_variety,
                    norm_grade=norm_grade,
                    norm_state=norm_state,
                    norm_district=norm_district,
                    norm_market=norm_market,
                    effective_from=effective_from,
                    effective_to=effective_to,
                    freshness_days=freshness_days,
                    max_pair_date_gap_days=max_pair_date_gap_days,
                    dataset_earliest=dataset_earliest,
                    dataset_latest=dataset_latest,
                    exclusions=[],
                )

            # Inspect valid-price observations within the date/freshness window grouped by variety, grade, price_unit
            window_where_sql = f"{base_where_sql} AND o.arrival_date >= ? AND o.arrival_date <= ? AND o.modal_price IS NOT NULL AND o.modal_price > 0 AND o.min_price > 0 AND o.max_price >= o.modal_price AND o.modal_price >= o.min_price"
            window_params = [*base_params, effective_from, effective_to]

            cohort_rows = conn.execute(
                f"""
                SELECT
                    TRIM(o.variety) AS variety,
                    TRIM(o.grade) AS grade,
                    TRIM(o.price_unit) AS price_unit,
                    COUNT(*) AS obs_count,
                    COUNT(DISTINCT COALESCE(NULLIF(TRIM(o.canonical_market_id), ''), o.state || '|' || o.district || '|' || o.market)) AS market_count,
                    MIN(o.arrival_date) AS earliest_date,
                    MAX(o.arrival_date) AS latest_date
                FROM market_observations o
                WHERE {window_where_sql}
                GROUP BY TRIM(o.variety), TRIM(o.grade), TRIM(o.price_unit)
                ORDER BY market_count DESC, obs_count DESC, latest_date DESC
                """,
                window_params,
            ).fetchall()

            exclusions: List[str] = []
            if bad_price_rows > 0:
                exclusions.append(
                    f"Excluded {bad_price_rows} observation(s) with missing, non-positive, or inconsistent min/modal/max prices."
                )

            if not cohort_rows:
                stale_note = (
                    f" Latest historical observation for {commodity_meta['display_crop']} is {all_time_latest} "
                    f"({(anchor_date_obj - date.fromisoformat(all_time_latest)).days} days before anchor {effective_to}). "
                    "Expand freshness_days or select an earlier date range to inspect historical snapshots."
                    if all_time_latest
                    else ""
                )
                return self._build_empty_response(
                    status="INSUFFICIENT_DATA",
                    reason=(
                        f"No valid observations for {commodity_meta['display_crop']} within {effective_from} to {effective_to}."
                        + stale_note
                    ),
                    crop=crop,
                    commodity_meta=commodity_meta,
                    norm_variety=norm_variety,
                    norm_grade=norm_grade,
                    norm_state=norm_state,
                    norm_district=norm_district,
                    norm_market=norm_market,
                    effective_from=effective_from,
                    effective_to=effective_to,
                    freshness_days=freshness_days,
                    max_pair_date_gap_days=max_pair_date_gap_days,
                    dataset_earliest=dataset_earliest,
                    dataset_latest=dataset_latest,
                    exclusions=exclusions,
                )

            supported_cohorts: List[dict] = []
            unsupported_unit_obs = 0
            unsupported_units: set[str] = set()
            for r in cohort_rows:
                factor = unit_conversion_factor(r["price_unit"])
                if factor is None:
                    unsupported_unit_obs += int(r["obs_count"])
                    unsupported_units.add(r["price_unit"] or "unknown")
                else:
                    supported_cohorts.append(
                        {
                            "variety": r["variety"] or "Standard",
                            "raw_variety": r["variety"],
                            "grade": r["grade"] or "Standard",
                            "raw_grade": r["grade"],
                            "price_unit": r["price_unit"],
                            "factor": factor,
                            "observation_count": int(r["obs_count"]),
                            "market_count": int(r["market_count"]),
                            "earliest_date": r["earliest_date"],
                            "latest_date": r["latest_date"],
                        }
                    )

            if unsupported_unit_obs > 0:
                exclusions.append(
                    f"Excluded {unsupported_unit_obs} observation(s) with unsupported or non-mass units ({', '.join(sorted(unsupported_units))})."
                )

            if not supported_cohorts:
                return self._build_empty_response(
                    status="INSUFFICIENT_DATA",
                    reason=(
                        f"All matching observations for {commodity_meta['display_crop']} use incompatible price units "
                        f"({', '.join(sorted(unsupported_units))}) that cannot be safely normalized to {CANONICAL_TARGET_UNIT}."
                    ),
                    crop=crop,
                    commodity_meta=commodity_meta,
                    norm_variety=norm_variety,
                    norm_grade=norm_grade,
                    norm_state=norm_state,
                    norm_district=norm_district,
                    norm_market=norm_market,
                    effective_from=effective_from,
                    effective_to=effective_to,
                    freshness_days=freshness_days,
                    max_pair_date_gap_days=max_pair_date_gap_days,
                    dataset_earliest=dataset_earliest,
                    dataset_latest=dataset_latest,
                    exclusions=exclusions,
                )

            # Match variety & grade strictly without silently merging distinct varieties or grades
            matching_cohorts = supported_cohorts
            if norm_variety is not None:
                matching_cohorts = [
                    c
                    for c in matching_cohorts
                    if c["raw_variety"].lower() == norm_variety.lower()
                    or (not c["raw_variety"] and norm_variety.lower() == "standard")
                ]
            if norm_grade is not None:
                matching_cohorts = [
                    c
                    for c in matching_cohorts
                    if c["raw_grade"].lower() == norm_grade.lower()
                    or (not c["raw_grade"] and norm_grade.lower() == "standard")
                ]

            if not matching_cohorts:
                available_groups = [
                    {
                        "variety": c["variety"],
                        "grade": c["grade"],
                        "price_unit": c["price_unit"],
                        "observation_count": c["observation_count"],
                        "market_count": c["market_count"],
                        "earliest_date": c["earliest_date"],
                        "latest_date": c["latest_date"],
                        "is_selected": False,
                    }
                    for c in supported_cohorts
                ]
                return self._build_empty_response(
                    status="NO_MATCH",
                    reason=(
                        f"No observations match requested variety={norm_variety!r}, grade={norm_grade!r} "
                        f"within {effective_from} to {effective_to}. Choose one of the {len(available_groups)} verified cohorts."
                    ),
                    crop=crop,
                    commodity_meta=commodity_meta,
                    norm_variety=norm_variety,
                    norm_grade=norm_grade,
                    norm_state=norm_state,
                    norm_district=norm_district,
                    norm_market=norm_market,
                    effective_from=effective_from,
                    effective_to=effective_to,
                    freshness_days=freshness_days,
                    max_pair_date_gap_days=max_pair_date_gap_days,
                    dataset_earliest=dataset_earliest,
                    dataset_latest=dataset_latest,
                    exclusions=exclusions,
                    available_variety_groups=available_groups,
                )

            # Group compatible unit cohorts that share the exact same (raw_variety, raw_grade)
            # Pick the best-populated exact (variety, grade) pair if user did not pin both
            by_vg: Dict[Tuple[str, str], List[dict]] = {}
            for c in matching_cohorts:
                by_vg.setdefault((c["raw_variety"], c["raw_grade"]), []).append(c)

            selected_vg = max(
                by_vg.keys(),
                key=lambda k: (
                    sum(item["market_count"] for item in by_vg[k]),
                    sum(item["observation_count"] for item in by_vg[k]),
                    max(item["latest_date"] for item in by_vg[k]),
                ),
            )
            sel_raw_variety, sel_raw_grade = selected_vg
            sel_display_variety = sel_raw_variety or "Standard"
            sel_display_grade = sel_raw_grade or "Standard"

            if len(by_vg) > 1:
                other_obs = sum(
                    c["observation_count"]
                    for vg, items in by_vg.items()
                    if vg != selected_vg
                    for c in items
                )
                exclusions.append(
                    f"Separated {len(by_vg) - 1} other variety/grade cohort(s) ({other_obs} observations) to avoid mixing incompatible varieties or grades with {sel_display_variety}/{sel_display_grade}."
                )

            available_groups = [
                {
                    "variety": c["variety"],
                    "grade": c["grade"],
                    "price_unit": c["price_unit"],
                    "observation_count": c["observation_count"],
                    "market_count": c["market_count"],
                    "earliest_date": c["earliest_date"],
                    "latest_date": c["latest_date"],
                    "is_selected": (c["raw_variety"], c["raw_grade"]) == selected_vg,
                }
                for c in supported_cohorts
            ]

            # Build unit conversion CASE expression for supported units inside SQL aggregation
            supported_unit_sql_list = ", ".join(f"'{u}'" for u in SUPPORTED_UNIT_TO_QUINTAL_FACTOR)
            unit_case_sql = (
                "CASE LOWER(REPLACE(TRIM(o.price_unit), ' ', '')) "
                + " ".join(f"WHEN '{u}' THEN {factor}" for u, factor in SUPPORTED_UNIT_TO_QUINTAL_FACTOR.items())
                + " ELSE NULL END"
            )

            cohort_where_sql = (
                f"{window_where_sql} "
                "AND TRIM(o.variety) = ? AND TRIM(o.grade) = ? "
                f"AND LOWER(REPLACE(TRIM(o.price_unit), ' ', '')) IN ({supported_unit_sql_list})"
            )
            cohort_params = [*window_params, sel_raw_variety, sel_raw_grade]

            # Deduplicate exact duplicate (arrival_date, state, district, market, variety, grade) rows
            # and aggregate per market directly in SQLite!
            market_rows = conn.execute(
                f"""
                WITH deduped AS (
                    SELECT
                        o.arrival_date,
                        o.state,
                        o.district,
                        o.market,
                        TRIM(o.variety) AS variety,
                        TRIM(o.grade) AS grade,
                        o.canonical_market_id,
                        TRIM(o.price_unit) AS source_price_unit,
                        ROUND(o.modal_price * ({unit_case_sql}), 2) AS norm_modal_price,
                        ROUND(o.min_price * ({unit_case_sql}), 2) AS norm_min_price,
                        ROUND(o.max_price * ({unit_case_sql}), 2) AS norm_max_price,
                        o.source_dataset_id,
                        o.source_name,
                        o.verification_status,
                        ROW_NUMBER() OVER (
                            PARTITION BY o.arrival_date, o.state, o.district, o.market, TRIM(o.variety), TRIM(o.grade)
                            ORDER BY o.ingested_at DESC, o.id DESC
                        ) AS rn
                    FROM market_observations o
                    WHERE {cohort_where_sql}
                ),
                clean_obs AS (
                    SELECT
                        *,
                        COALESCE(NULLIF(TRIM(canonical_market_id), ''), state || '|' || district || '|' || market) AS mkt_key
                    FROM deduped
                    WHERE rn = 1
                ),
                latest_per_market AS (
                    SELECT
                        *,
                        ROW_NUMBER() OVER (PARTITION BY mkt_key ORDER BY arrival_date DESC) AS lrn
                    FROM clean_obs
                ),
                agg_per_market AS (
                    SELECT
                        mkt_key,
                        COUNT(*) AS obs_count,
                        MIN(arrival_date) AS earliest_arrival_date,
                        MAX(arrival_date) AS latest_arrival_date,
                        ROUND(AVG(norm_modal_price), 2) AS period_mean_modal_price,
                        ROUND(MIN(norm_modal_price), 2) AS period_min_modal_price,
                        ROUND(MAX(norm_modal_price), 2) AS period_max_modal_price
                    FROM clean_obs
                    GROUP BY mkt_key
                )
                SELECT
                    l.mkt_key,
                    l.canonical_market_id,
                    l.market AS market_name,
                    l.state,
                    l.district,
                    l.variety,
                    l.grade,
                    l.source_price_unit,
                    l.arrival_date AS latest_arrival_date,
                    a.earliest_arrival_date,
                    a.obs_count,
                    l.norm_modal_price AS latest_modal_price,
                    l.norm_min_price AS latest_min_price,
                    l.norm_max_price AS latest_max_price,
                    a.period_mean_modal_price,
                    a.period_min_modal_price,
                    a.period_max_modal_price,
                    l.source_dataset_id,
                    l.source_name,
                    l.verification_status,
                    m.lat AS m_lat,
                    m.lng AS m_lng,
                    COALESCE(m.coordinate_granularity, 'none') AS coordinate_granularity
                FROM latest_per_market l
                JOIN agg_per_market a ON l.mkt_key = a.mkt_key
                LEFT JOIN agricultural_markets m ON l.canonical_market_id = m.market_id
                WHERE l.lrn = 1
                ORDER BY l.norm_modal_price DESC, l.arrival_date DESC, l.market ASC
                LIMIT ?
                """,
                [*cohort_params, limit_markets],
            ).fetchall()

            # Check duplicate count removed by deduped CTE
            dup_stats = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS raw_cnt,
                    COUNT(DISTINCT arrival_date || '|' || state || '|' || district || '|' || market) AS uniq_cnt
                FROM market_observations o
                WHERE {cohort_where_sql}
                """,
                cohort_params,
            ).fetchone()
            dup_removed = int((dup_stats["raw_cnt"] or 0) - (dup_stats["uniq_cnt"] or 0)) if dup_stats else 0
            if dup_removed > 0:
                exclusions.append(
                    f"Deduplicated {dup_removed} duplicate market-date observation(s) before aggregation."
                )

            # Fetch per-market modal series for median, volatility, and historical trend curves
            mkt_keys = [r["mkt_key"] for r in market_rows]
            trends_by_market: Dict[str, List[dict]] = {k: [] for k in mkt_keys}
            if mkt_keys:
                placeholders = ", ".join("?" for _ in mkt_keys)
                series_rows = conn.execute(
                    f"""
                    WITH deduped AS (
                        SELECT
                            o.arrival_date,
                            COALESCE(NULLIF(TRIM(o.canonical_market_id), ''), o.state || '|' || o.district || '|' || o.market) AS mkt_key,
                            ROUND(o.modal_price * ({unit_case_sql}), 2) AS norm_modal_price,
                            ROUND(o.min_price * ({unit_case_sql}), 2) AS norm_min_price,
                            ROUND(o.max_price * ({unit_case_sql}), 2) AS norm_max_price,
                            ROW_NUMBER() OVER (
                                PARTITION BY o.arrival_date, o.state, o.district, o.market, TRIM(o.variety), TRIM(o.grade)
                                ORDER BY o.ingested_at DESC, o.id DESC
                            ) AS rn
                        FROM market_observations o
                        WHERE {cohort_where_sql}
                    )
                    SELECT mkt_key, arrival_date, norm_modal_price, norm_min_price, norm_max_price
                    FROM deduped
                    WHERE rn = 1 AND mkt_key IN ({placeholders})
                    ORDER BY arrival_date ASC
                    """,
                    [*cohort_params, *mkt_keys],
                ).fetchall()
                for sr in series_rows:
                    trends_by_market.setdefault(sr["mkt_key"], []).append(
                        {
                            "arrival_date": sr["arrival_date"],
                            "modal_price": float(sr["norm_modal_price"]),
                            "min_price": float(sr["norm_min_price"]),
                            "max_price": float(sr["norm_max_price"]),
                            "price_unit": CANONICAL_TARGET_UNIT,
                        }
                    )

        cohort_anchor_date_str = max(r["latest_arrival_date"] for r in market_rows)
        cohort_anchor_date = date.fromisoformat(cohort_anchor_date_str)
        earliest_latest_date_str = min(r["latest_arrival_date"] for r in market_rows)
        date_spread_days = (cohort_anchor_date - date.fromisoformat(earliest_latest_date_str)).days

        markets_out: List[dict] = []
        unverified_coords_count = 0
        source_datasets: set[str] = set()
        source_names: set[str] = set()

        for r in market_rows:
            mk = r["mkt_key"]
            pts = trends_by_market.get(mk, [])
            modals = [p["modal_price"] for p in pts] or [float(r["latest_modal_price"])]
            period_median = round(float(statistics.median(modals)), 2)
            vol_pct: Optional[float] = None
            if len(modals) >= 2:
                mean_v = float(statistics.mean(modals))
                if mean_v > 0:
                    vol_pct = round((float(statistics.stdev(modals)) / mean_v) * 100.0, 2)

            lat = r["m_lat"]
            lng = r["m_lng"]
            coords_ok = (
                lat is not None
                and lng is not None
                and math.isfinite(float(lat))
                and math.isfinite(float(lng))
            )
            if not coords_ok:
                unverified_coords_count += 1

            latest_d = date.fromisoformat(r["latest_arrival_date"])
            fresh_days = max(0, (anchor_date_obj - latest_d).days)
            gap_vs_anchor = max(0, (cohort_anchor_date - latest_d).days)

            source_datasets.add(r["source_dataset_id"])
            source_names.add(r["source_name"])

            markets_out.append(
                {
                    "market_key": mk,
                    "canonical_market_id": r["canonical_market_id"],
                    "market_name": r["market_name"],
                    "state": r["state"],
                    "district": r["district"],
                    "variety": sel_display_variety,
                    "grade": sel_display_grade,
                    "price_unit": CANONICAL_TARGET_UNIT,
                    "source_price_unit": r["source_price_unit"],
                    "currency": "INR",
                    "latest_arrival_date": r["latest_arrival_date"],
                    "earliest_arrival_date": r["earliest_arrival_date"],
                    "observation_count": int(r["obs_count"]),
                    "latest_modal_price": round(float(r["latest_modal_price"]), 2),
                    "latest_min_price": round(float(r["latest_min_price"]), 2),
                    "latest_max_price": round(float(r["latest_max_price"]), 2),
                    "period_mean_modal_price": round(float(r["period_mean_modal_price"]), 2),
                    "period_median_modal_price": period_median,
                    "period_min_modal_price": round(float(r["period_min_modal_price"]), 2),
                    "period_max_modal_price": round(float(r["period_max_modal_price"]), 2),
                    "volatility_pct": vol_pct,
                    "freshness_days": fresh_days,
                    "freshness_status": classify_freshness(fresh_days),
                    "date_gap_vs_anchor_days": gap_vs_anchor,
                    "coordinates_verified": coords_ok,
                    "lat": float(lat) if coords_ok else None,
                    "lng": float(lng) if coords_ok else None,
                    "coordinate_granularity": r["coordinate_granularity"] if coords_ok else "none",
                    "source_dataset_id": r["source_dataset_id"],
                    "source_name": r["source_name"],
                    "verification_status": r["verification_status"],
                }
            )

        if unverified_coords_count > 0:
            exclusions.append(
                f"{unverified_coords_count} of {len(markets_out)} compared market(s) lack verified finite coordinates and are excluded from distance calculations."
            )

        if len(markets_out) < 2:
            return self._build_empty_response(
                status="INSUFFICIENT_DATA",
                reason=(
                    f"Only {len(markets_out)} comparable market found for {commodity_meta['display_crop']} "
                    f"({sel_display_variety}/{sel_display_grade}) within {effective_from} to {effective_to}. "
                    "At least 2 verified markets are required for cross-mandi comparison."
                ),
                crop=crop,
                commodity_meta=commodity_meta,
                norm_variety=sel_display_variety,
                norm_grade=sel_display_grade,
                norm_state=norm_state,
                norm_district=norm_district,
                norm_market=norm_market,
                effective_from=effective_from,
                effective_to=effective_to,
                freshness_days=freshness_days,
                max_pair_date_gap_days=max_pair_date_gap_days,
                dataset_earliest=dataset_earliest,
                dataset_latest=dataset_latest,
                exclusions=exclusions,
                available_variety_groups=available_groups,
                markets=markets_out,
                source_datasets=sorted(source_datasets),
                source_names=sorted(source_names),
            )

        if date_spread_days > 0:
            exclusions.append(
                f"Latest observation dates vary by up to {date_spread_days} day(s) across compared markets (anchor: {cohort_anchor_date_str}); date gaps are disclosed per market and pair."
            )

        latest_prices = [m["latest_modal_price"] for m in markets_out]
        highest_mkt = max(markets_out, key=lambda m: m["latest_modal_price"])
        lowest_mkt = min(markets_out, key=lambda m: m["latest_modal_price"])
        abs_spread = round(highest_mkt["latest_modal_price"] - lowest_mkt["latest_modal_price"], 2)
        pct_spread = (
            round((abs_spread / lowest_mkt["latest_modal_price"]) * 100.0, 2)
            if lowest_mkt["latest_modal_price"] > 0
            else 0.0
        )

        spread_summary = {
            "comparable_market_count": len(markets_out),
            "total_observations": sum(m["observation_count"] for m in markets_out),
            "highest_price": highest_mkt["latest_modal_price"],
            "highest_market_name": highest_mkt["market_name"],
            "highest_market_state": highest_mkt["state"],
            "highest_arrival_date": highest_mkt["latest_arrival_date"],
            "lowest_price": lowest_mkt["latest_modal_price"],
            "lowest_market_name": lowest_mkt["market_name"],
            "lowest_market_state": lowest_mkt["state"],
            "lowest_arrival_date": lowest_mkt["latest_arrival_date"],
            "mean_price": round(float(statistics.mean(latest_prices)), 2),
            "median_price": round(float(statistics.median(latest_prices)), 2),
            "absolute_spread": abs_spread,
            "percentage_spread": pct_spread,
            "price_unit": CANONICAL_TARGET_UNIT,
            "currency": "INR",
            "anchor_latest_date": cohort_anchor_date_str,
            "date_spread_days": date_spread_days,
            "date_alignment_disclosed": True,
        }

        # Evidence-backed opportunity candidates (bounded by max_pair_date_gap_days)
        opportunities, skipped_date_gap_pairs = self._build_opportunities(
            markets=markets_out,
            commodity=commodity_meta["display_crop"],
            canonical_crop_id=commodity_meta["resolved_crop_id"],
            variety=sel_display_variety,
            grade=sel_display_grade,
            max_pair_date_gap_days=max_pair_date_gap_days,
            limit_opportunities=limit_opportunities,
        )
        if skipped_date_gap_pairs > 0:
            exclusions.append(
                f"Excluded {skipped_date_gap_pairs} candidate market pair(s) whose observation dates differed by more than {max_pair_date_gap_days} day(s)."
            )

        # Historical trend series for up to top 6 markets by observation depth & spread extremes
        trend_candidates: List[dict] = []
        seen_keys: set[str] = set()
        for candidate in [highest_mkt, lowest_mkt, *sorted(markets_out, key=lambda m: (-m["observation_count"], -m["latest_modal_price"]))]:
            if candidate["market_key"] not in seen_keys:
                seen_keys.add(candidate["market_key"])
                trend_candidates.append(candidate)
            if len(trend_candidates) >= 6:
                break

        historical_trends = [
            {
                "market_key": m["market_key"],
                "market_name": m["market_name"],
                "state": m["state"],
                "district": m["district"],
                "variety": sel_display_variety,
                "grade": sel_display_grade,
                "observation_count": m["observation_count"],
                "points": trends_by_market.get(m["market_key"], []),
            }
            for m in trend_candidates
        ]

        confidence, confidence_reasons = self._evaluate_confidence(
            markets=markets_out,
            date_spread_days=date_spread_days,
            opportunities=opportunities,
        )

        return {
            "status": "AVAILABLE",
            "status_reason": (
                f"Compared {len(markets_out)} verified mandis for {commodity_meta['display_crop']} "
                f"({sel_display_variety}/{sel_display_grade}) across {spread_summary['total_observations']} observations."
            ),
            "query_context": {
                "crop": crop,
                "resolved_crop_id": commodity_meta["resolved_crop_id"],
                "display_crop": commodity_meta["display_crop"],
                "variety": sel_display_variety,
                "grade": sel_display_grade,
                "state": norm_state,
                "district": norm_district,
                "market": norm_market,
                "date_from": effective_from,
                "date_to": effective_to,
                "freshness_days": freshness_days,
                "max_pair_date_gap_days": max_pair_date_gap_days,
                "matched_unit": CANONICAL_TARGET_UNIT,
            },
            "dataset_earliest_date": dataset_earliest,
            "dataset_latest_date": dataset_latest,
            "available_variety_groups": available_groups,
            "comparison_confidence": confidence,
            "confidence_reasons": confidence_reasons,
            "spread_summary": spread_summary,
            "markets": markets_out,
            "opportunities": opportunities,
            "historical_trends": historical_trends,
            "exclusions": exclusions,
            "provenance": {
                "source_datasets": sorted(source_datasets),
                "source_names": sorted(source_names),
                "data_classification": "HISTORICAL_OBSERVATION",
                "is_synthetic": False,
                "coverage_scope": "India-focused AGMARKNET wholesale market observations (not globally complete)",
                "commodity_matching_rule": commodity_meta["matching_rule"],
                "unit_normalization_rule": (
                    "Exact INR/quintal preserved; INR/kg (x100) and INR/tonne (x0.1) normalized strictly; "
                    "non-mass or foreign-currency units excluded."
                ),
                "disclaimer": (
                    "Historical official AGMARKNET observations — not live ticker prices or guaranteed net profit. "
                    "Observed spreads require local verification of freight, mandi fees, grading, and moisture deductions."
                ),
            },
        }

    def get_market_trends(
        self,
        *,
        crop: str,
        variety: Optional[str] = None,
        grade: Optional[str] = None,
        state: Optional[str] = None,
        market_keys: Optional[Sequence[str]] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        freshness_days: int = 90,
        limit_markets: int = 5,
    ) -> dict:
        if limit_markets < 1 or limit_markets > 10:
            raise ValueError("limit_markets must be between 1 and 10.")
        comparison = self.compare_markets(
            crop=crop,
            variety=variety,
            grade=grade,
            state=state,
            date_from=date_from,
            date_to=date_to,
            freshness_days=freshness_days,
            limit_markets=max(2, limit_markets * 3),
        )
        all_trends = comparison["historical_trends"]
        if market_keys:
            wanted = {k.strip() for k in market_keys if k and k.strip()}
            filtered = [t for t in all_trends if t["market_key"] in wanted]
            series = filtered[:limit_markets]
        else:
            series = all_trends[:limit_markets]

        return {
            "status": comparison["status"],
            "status_reason": comparison["status_reason"],
            "crop": comparison["query_context"]["display_crop"],
            "resolved_crop_id": comparison["query_context"]["resolved_crop_id"],
            "variety": comparison["query_context"]["variety"] or "Standard",
            "grade": comparison["query_context"]["grade"] or "Standard",
            "price_unit": CANONICAL_TARGET_UNIT,
            "series": series,
            "provenance": comparison["provenance"],
        }

    def _build_opportunities(
        self,
        *,
        markets: List[dict],
        commodity: str,
        canonical_crop_id: Optional[str],
        variety: str,
        grade: str,
        max_pair_date_gap_days: int,
        limit_opportunities: int,
    ) -> Tuple[List[dict], int]:
        candidates: List[dict] = []
        skipped_gap = 0
        # Evaluate top lower-price origins against top higher-price destinations
        sorted_asc = sorted(markets, key=lambda m: m["latest_modal_price"])
        sorted_desc = sorted(markets, key=lambda m: -m["latest_modal_price"])

        origins = sorted_asc[: min(12, len(sorted_asc))]
        destinations = sorted_desc[: min(12, len(sorted_desc))]
        seen_pairs: set[Tuple[str, str]] = set()

        for dest in destinations:
            for orig in origins:
                if dest["market_key"] == orig["market_key"]:
                    continue
                pair_id = (orig["market_key"], dest["market_key"])
                if pair_id in seen_pairs:
                    continue
                diff = round(dest["latest_modal_price"] - orig["latest_modal_price"], 2)
                if diff <= 0:
                    continue
                seen_pairs.add(pair_id)

                d_orig = date.fromisoformat(orig["latest_arrival_date"])
                d_dest = date.fromisoformat(dest["latest_arrival_date"])
                date_gap = abs((d_dest - d_orig).days)
                if date_gap > max_pair_date_gap_days:
                    skipped_gap += 1
                    continue

                pct_diff = round((diff / orig["latest_modal_price"]) * 100.0, 2) if orig["latest_modal_price"] > 0 else 0.0
                pair_freshness = max(orig["freshness_days"], dest["freshness_days"])

                both_coords = orig["coordinates_verified"] and dest["coordinates_verified"]
                one_coord = orig["coordinates_verified"] or dest["coordinates_verified"]
                if both_coords and orig["lat"] is not None and orig["lng"] is not None and dest["lat"] is not None and dest["lng"] is not None:
                    geo_conf = "VERIFIED_BOTH"
                    dist_km: Optional[float] = haversine_km(orig["lat"], orig["lng"], dest["lat"], dest["lng"])
                elif one_coord:
                    geo_conf = "VERIFIED_ONE"
                    dist_km = None
                else:
                    geo_conf = "UNVERIFIED_COORDINATES"
                    dist_km = None

                pair_exclusions: List[str] = []
                if date_gap > 0:
                    pair_exclusions.append(f"Observation dates differ by {date_gap} day(s).")
                if not both_coords:
                    pair_exclusions.append("Distance omitted: at least one market lacks verified coordinates.")
                if orig["observation_count"] < 2 or dest["observation_count"] < 2:
                    pair_exclusions.append("Single-day snapshot at one or both markets; verify recurring arrivals.")

                candidates.append(
                    {
                        "commodity": commodity,
                        "canonical_crop_id": canonical_crop_id,
                        "variety": variety,
                        "grade": grade,
                        "origin_market_name": orig["market_name"],
                        "origin_state": orig["state"],
                        "origin_district": orig["district"],
                        "origin_market_id": orig["canonical_market_id"],
                        "origin_date": orig["latest_arrival_date"],
                        "origin_modal_price": orig["latest_modal_price"],
                        "origin_obs_count": orig["observation_count"],
                        "origin_coords_verified": orig["coordinates_verified"],
                        "destination_market_name": dest["market_name"],
                        "destination_state": dest["state"],
                        "destination_district": dest["district"],
                        "destination_market_id": dest["canonical_market_id"],
                        "destination_date": dest["latest_arrival_date"],
                        "destination_modal_price": dest["latest_modal_price"],
                        "destination_obs_count": dest["observation_count"],
                        "destination_coords_verified": dest["coordinates_verified"],
                        "price_unit": CANONICAL_TARGET_UNIT,
                        "currency": "INR",
                        "observed_price_difference": diff,
                        "percentage_difference": pct_diff,
                        "observation_date_gap_days": date_gap,
                        "freshness_days": pair_freshness,
                        "freshness_status": classify_freshness(pair_freshness),
                        "geographic_confidence": geo_conf,
                        "distance_km": dist_km,
                        "opportunity_label": "Potential price opportunity",
                        "profit_disclaimer": (
                            "Observed price difference only — not net profit. Further cost verification required "
                            "(transport, mandi commission, loading, grading, and spoilage are not modeled in P1.1)."
                        ),
                        "exclusions": pair_exclusions,
                    }
                )

        candidates.sort(key=lambda c: (-c["observed_price_difference"], c["observation_date_gap_days"], c["freshness_days"]))
        return candidates[:limit_opportunities], skipped_gap

    def _evaluate_confidence(
        self,
        *,
        markets: List[dict],
        date_spread_days: int,
        opportunities: List[dict],
    ) -> Tuple[str, List[str]]:
        reasons: List[str] = []
        verified_geo_markets = sum(1 for m in markets if m["coordinates_verified"])
        max_freshness = max(m["freshness_days"] for m in markets)
        multi_obs_markets = sum(1 for m in markets if m["observation_count"] >= 2)

        if len(markets) >= 4 and date_spread_days <= 3 and max_freshness <= 14 and multi_obs_markets >= 2:
            level = "HIGH"
            reasons.append(f"{len(markets)} comparable markets within <=3d date alignment and <=14d freshness.")
        elif len(markets) >= 2 and date_spread_days <= 14 and max_freshness <= 45:
            level = "MODERATE"
            reasons.append(f"{len(markets)} comparable markets with <=14d cross-market date spread.")
        else:
            level = "LOW"
            reasons.append(
                f"Wide date spread ({date_spread_days}d) or older observations (up to {max_freshness}d old)."
            )

        if verified_geo_markets == 0:
            reasons.append("No compared markets currently carry verified coordinates; distance metrics are omitted.")
        elif verified_geo_markets < len(markets):
            reasons.append(
                f"{verified_geo_markets} of {len(markets)} compared markets have verified coordinates."
            )
        if not opportunities:
            reasons.append("No positive price-spread pairs qualified within the configured max_pair_date_gap_days.")
        return level, reasons

    def _build_empty_response(
        self,
        *,
        status: str,
        reason: str,
        crop: str,
        commodity_meta: dict,
        norm_variety: Optional[str],
        norm_grade: Optional[str],
        norm_state: Optional[str],
        norm_district: Optional[str],
        norm_market: Optional[str],
        effective_from: str,
        effective_to: str,
        freshness_days: int,
        max_pair_date_gap_days: int,
        dataset_earliest: Optional[str],
        dataset_latest: Optional[str],
        exclusions: List[str],
        available_variety_groups: Optional[List[dict]] = None,
        markets: Optional[List[dict]] = None,
        source_datasets: Optional[List[str]] = None,
        source_names: Optional[List[str]] = None,
    ) -> dict:
        return {
            "status": status,
            "status_reason": reason,
            "query_context": {
                "crop": crop,
                "resolved_crop_id": commodity_meta["resolved_crop_id"],
                "display_crop": commodity_meta["display_crop"],
                "variety": norm_variety,
                "grade": norm_grade,
                "state": norm_state,
                "district": norm_district,
                "market": norm_market,
                "date_from": effective_from,
                "date_to": effective_to,
                "freshness_days": freshness_days,
                "max_pair_date_gap_days": max_pair_date_gap_days,
                "matched_unit": CANONICAL_TARGET_UNIT,
            },
            "dataset_earliest_date": dataset_earliest,
            "dataset_latest_date": dataset_latest,
            "available_variety_groups": available_variety_groups or [],
            "comparison_confidence": "INSUFFICIENT_DATA",
            "confidence_reasons": [reason],
            "spread_summary": None,
            "markets": markets or [],
            "opportunities": [],
            "historical_trends": [],
            "exclusions": exclusions,
            "provenance": {
                "source_datasets": source_datasets or [],
                "source_names": source_names or [],
                "data_classification": "HISTORICAL_OBSERVATION",
                "is_synthetic": False,
                "coverage_scope": "India-focused AGMARKNET wholesale market observations (not globally complete)",
                "commodity_matching_rule": commodity_meta["matching_rule"],
                "unit_normalization_rule": (
                    "Exact INR/quintal preserved; INR/kg (x100) and INR/tonne (x0.1) normalized strictly; "
                    "non-mass or foreign-currency units excluded."
                ),
                "disclaimer": (
                    "Historical official AGMARKNET observations — not live ticker prices or guaranteed net profit."
                ),
            },
        }
