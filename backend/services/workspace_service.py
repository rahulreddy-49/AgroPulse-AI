"""
P1.4 Saved User Workspace & Personalization Service.

Extends `agropulse_app.db` (Migration v3) with user-owned:
- Saved Markets (`user_saved_markets`) validated strictly against `agropulse_market.db`
  `agricultural_markets` / `mandi_registry` without inventing coordinates or prices.
- Saved Crops (`user_saved_crops`) validated strictly against `crop_registry` and verified
  AGMARKNET varieties/grades, enforcing one default crop per user.
- Dashboard Widget Layout (`user_dashboard_layouts`) validated against a canonical
  live-backed widget registry (`MAX_DASHBOARD_WIDGETS = 9`), preserving default layout fallback.
- Recent Activity (`user_recent_activity`) bounded per user (`MAX_RECENT_ACTIVITY_PER_USER`),
  tracking only approved resource types with deduplication and strict secret/PII scrubbing.
- Integration with existing Farm Economics scenarios (`FarmEconomicsScenarioStore`) by ID only,
  never duplicating scenario calculation inputs or outputs.
"""

from __future__ import annotations

from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sqlite3
from typing import Any, Dict, List, Optional, Tuple
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.app_db import AppDatabase
from services.crop_registry import CropRegistry, crop_registry
from services.farm_economics_service import FarmEconomicsScenarioStore
from services.mandi_registry import MandiRegistry, mandi_registry
from services.market_repository import get_market_db_path


MAX_SAVED_MARKETS_PER_USER = 50
MAX_SAVED_CROPS_PER_USER = 50
MAX_RECENT_ACTIVITY_PER_USER = 25
MAX_DASHBOARD_WIDGETS = 9

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_FORBIDDEN_METADATA_FRAGMENTS = (
    "password",
    "token",
    "secret",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "session",
    "refresh",
    "csrf",
    "url",
    "http://",
    "https://",
)

SUPPORTED_WIDGET_REGISTRY: Tuple[Dict[str, Any], ...] = (
    {
        "widget_id": "favourite_markets",
        "title": "Favourite Markets",
        "description": "Pinned canonical mandis and followed commodity context.",
        "data_source": "/workspace/markets",
        "default_visible": True,
        "default_order": 0,
    },
    {
        "widget_id": "my_crops",
        "title": "My Crops",
        "description": "Saved crops, preferred varieties/grades, and default crop quick links.",
        "data_source": "/workspace/crops",
        "default_visible": True,
        "default_order": 1,
    },
    {
        "widget_id": "cross_mandi_opportunities",
        "title": "Cross-Mandi Opportunities",
        "description": "Verified AGMARKNET price spreads for saved crops.",
        "data_source": "/markets/compare",
        "default_visible": True,
        "default_order": 2,
    },
    {
        "widget_id": "market_price_trends",
        "title": "Market Price Trends",
        "description": "Observed modal & daily arrival trend curves.",
        "data_source": "/market-price",
        "default_visible": True,
        "default_order": 3,
    },
    {
        "widget_id": "forecast_summary",
        "title": "Forecast Summary",
        "description": "Causal walk-forward statistical baseline horizon coverage.",
        "data_source": "/forecast/statistical/coverage",
        "default_visible": True,
        "default_order": 4,
    },
    {
        "widget_id": "weather_summary",
        "title": "Weather Summary",
        "description": "Live weather & Open-Meteo 7-day forecast for preferred market location.",
        "data_source": "/weather",
        "default_visible": True,
        "default_order": 5,
    },
    {
        "widget_id": "farm_economics_scenarios",
        "title": "Farm Economics Scenarios",
        "description": "Direct shortcuts to user-owned saved cost & net-return scenarios.",
        "data_source": "/economics/scenarios",
        "default_visible": True,
        "default_order": 6,
    },
    {
        "widget_id": "recent_activity",
        "title": "Recent Activity",
        "description": "Bounded resume shortcuts for recently opened crops, markets, comparisons & scenarios.",
        "data_source": "/workspace/activity",
        "default_visible": True,
        "default_order": 7,
    },
    {
        "widget_id": "data_coverage_summary",
        "title": "Data Coverage Summary",
        "description": "Live AGMARKNET verified observation counts and date window.",
        "data_source": "/market/coverage",
        "default_visible": False,
        "default_order": 8,
    },
)

SUPPORTED_WIDGET_IDS = {w["widget_id"] for w in SUPPORTED_WIDGET_REGISTRY}
WIDGET_META_BY_ID = {w["widget_id"]: w for w in SUPPORTED_WIDGET_REGISTRY}

SUPPORTED_ACTIVITY_RESOURCE_PAIRS: Dict[str, str] = {
    "VIEW_COMMODITY": "crop",
    "OPEN_MARKET_COMPARISON": "market_comparison",
    "OPEN_MARKET_DETAIL": "market",
    "OPEN_ECONOMICS_SCENARIO": "farm_economics_scenario",
}


class DuplicateWorkspaceItemError(ValueError):
    """Raised when attempting to add a duplicate user-owned market or crop."""


def _clean_text(val: Optional[str], max_len: int = 160) -> str:
    cleaned = _CONTROL_CHAR_RE.sub("", str(val or "").strip())
    return html.escape(cleaned[:max_len], quote=True)


def _sanitize_activity_metadata(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(meta, dict):
        return {}
    safe: Dict[str, Any] = {}
    for k, v in list(meta.items())[:8]:
        k_str = re.sub(r"[^a-zA-Z0-9_]", "", str(k).strip())[:40]
        if not k_str:
            continue
        k_low = k_str.lower()
        if any(frag in k_low for frag in _FORBIDDEN_METADATA_FRAGMENTS):
            continue
        if isinstance(v, (int, float, bool)) or v is None:
            safe[k_str] = v
        else:
            val_str = _CONTROL_CHAR_RE.sub("", str(v).strip())[:100]
            if any(frag in val_str.lower() for frag in ("http://", "https://", "bearer ", "eyj")):
                continue
            safe[k_str] = html.escape(val_str, quote=True)
    return safe


# =============================================================================
# PYDANTIC SCHEMAS (strict extra="forbid" prevents arbitrary client user_id injection)
# =============================================================================


class SavedMarketCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical_market_id: str = Field(..., min_length=2, max_length=160)
    followed_crop_id: str = Field("", max_length=80)
    preferred_variety: str = Field("", max_length=80)
    preferred_grade: str = Field("", max_length=80)
    notes: str = Field("", max_length=240)

    @field_validator("canonical_market_id", "followed_crop_id", "preferred_variety", "preferred_grade")
    @classmethod
    def clean_ident(cls, v: str) -> str:
        return _CONTROL_CHAR_RE.sub("", str(v or "").strip())

    @field_validator("notes")
    @classmethod
    def clean_notes(cls, v: str) -> str:
        return _clean_text(v, max_len=240)


class SavedMarketUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    followed_crop_id: Optional[str] = Field(None, max_length=80)
    preferred_variety: Optional[str] = Field(None, max_length=80)
    preferred_grade: Optional[str] = Field(None, max_length=80)
    notes: Optional[str] = Field(None, max_length=240)


class ReorderIdsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordered_ids: List[str] = Field(..., min_length=1, max_length=100)


class SavedCropCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical_crop_id: str = Field(..., min_length=1, max_length=80)
    preferred_variety: str = Field("", max_length=80)
    preferred_grade: str = Field("", max_length=80)
    is_default: bool = Field(False)

    @field_validator("canonical_crop_id", "preferred_variety", "preferred_grade")
    @classmethod
    def clean_fields(cls, v: str) -> str:
        return _CONTROL_CHAR_RE.sub("", str(v or "").strip())


class SavedCropUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_variety: Optional[str] = Field(None, max_length=80)
    preferred_grade: Optional[str] = Field(None, max_length=80)
    is_default: Optional[bool] = None


class DashboardWidgetConfigItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    widget_id: str = Field(..., min_length=2, max_length=64)
    visible: bool = Field(True)


class DashboardLayoutUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    widgets: List[DashboardWidgetConfigItem] = Field(..., min_length=1, max_length=MAX_DASHBOARD_WIDGETS)
    display_prefs: Dict[str, Any] = Field(default_factory=dict)


class RecentActivityCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_type: str = Field(..., min_length=3, max_length=48)
    resource_type: str = Field(..., min_length=2, max_length=48)
    resource_id: str = Field(..., min_length=1, max_length=160)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("activity_type", "resource_type", "resource_id")
    @classmethod
    def clean_tokens(cls, v: str) -> str:
        return _CONTROL_CHAR_RE.sub("", str(v or "").strip())


class WorkspacePersonalizationService:
    """Service coordinating canonical validation & ownership-enforced personalization."""

    def __init__(
        self,
        *,
        app_db: AppDatabase,
        market_db_path: Optional[Path] = None,
        crop_reg: CropRegistry = crop_registry,
        mandi_reg: MandiRegistry = mandi_registry,
        max_recent_activity: int = MAX_RECENT_ACTIVITY_PER_USER,
    ) -> None:
        self.db = app_db
        self.market_db_path = Path(market_db_path) if market_db_path else get_market_db_path()
        self.crop_registry = crop_reg
        self.mandi_registry = mandi_reg
        self.max_recent_activity = max(1, min(100, int(max_recent_activity)))

    def _open_market_ro(self) -> sqlite3.Connection:
        if not self.market_db_path.exists():
            raise FileNotFoundError("Verified market database is unavailable.")
        conn = sqlite3.connect(f"file:{self.market_db_path.as_posix()}?mode=ro", uri=True, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000;")
        return conn

    # -------------------------------------------------------------------------
    # Canonical Market & Crop Registry Lookups (Read-Only)
    # -------------------------------------------------------------------------

    def resolve_canonical_market(self, canonical_market_id: str) -> Dict[str, Any]:
        cid = str(canonical_market_id or "").strip()
        if not cid:
            raise ValueError("canonical_market_id is required.")

        # Primary lookup in verified agricultural_markets table
        if self.market_db_path.exists():
            conn = self._open_market_ro()
            try:
                row = conn.execute(
                    """
                    SELECT market_id, country_iso2, admin_level_1, admin_level_2, market_name,
                           lat, lng, coordinate_granularity, agmarknet_verified,
                           observation_count, verification_status
                    FROM agricultural_markets
                    WHERE market_id = ?
                    """,
                    (cid,),
                ).fetchone()
                if row is not None:
                    lat_val = float(row["lat"]) if row["lat"] is not None else None
                    lng_val = float(row["lng"]) if row["lng"] is not None else None
                    return {
                        "canonical_market_id": str(row["market_id"]),
                        "market_name": str(row["market_name"]),
                        "state": str(row["admin_level_1"] or ""),
                        "district": str(row["admin_level_2"] or ""),
                        "country_iso2": str(row["country_iso2"] or "IN"),
                        "lat": lat_val,
                        "lng": lng_val,
                        "coordinates_verified": bool(lat_val is not None and lng_val is not None),
                        "coordinate_granularity": str(row["coordinate_granularity"] or "unverified"),
                        "agmarknet_verified": bool(row["agmarknet_verified"]),
                        "observation_count": int(row["observation_count"] or 0),
                        "verification_status": str(row["verification_status"] or "registered"),
                    }
            finally:
                conn.close()

        # Fallback lookup in seeded canonical mandi_registry
        reg_mkt = self.mandi_registry._markets.get(cid)
        if reg_mkt is not None:
            return {
                "canonical_market_id": reg_mkt.market_id,
                "market_name": reg_mkt.market_name,
                "state": reg_mkt.state,
                "district": reg_mkt.district,
                "country_iso2": "IN" if reg_mkt.country.lower() == "india" else reg_mkt.country,
                "lat": reg_mkt.lat,
                "lng": reg_mkt.lng,
                "coordinates_verified": bool(reg_mkt.lat is not None and reg_mkt.lng is not None),
                "coordinate_granularity": reg_mkt.coordinate_granularity,
                "agmarknet_verified": True,
                "observation_count": 0,
                "verification_status": "registry_seed",
            }

        raise ValueError(f"Unknown canonical_market_id: '{cid}'. Only registered platform markets may be saved.")

    def search_canonical_markets(
        self, *, query: str = "", state: str = "", limit: int = 30
    ) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(100, int(limit)))
        q = query.strip().lower()
        st = state.strip().lower()

        if self.market_db_path.exists():
            conn = self._open_market_ro()
            try:
                clauses = ["1=1"]
                params: List[Any] = []
                if q:
                    clauses.append("(LOWER(market_name) LIKE ? OR LOWER(admin_level_2) LIKE ? OR LOWER(market_id) LIKE ?)")
                    like_q = f"%{q}%"
                    params.extend([like_q, like_q, like_q])
                if st:
                    clauses.append("LOWER(admin_level_1) = ?")
                    params.append(st)
                rows = conn.execute(
                    f"""
                    SELECT market_id, country_iso2, admin_level_1, admin_level_2, market_name,
                           lat, lng, coordinate_granularity, agmarknet_verified,
                           observation_count, verification_status
                    FROM agricultural_markets
                    WHERE {' AND '.join(clauses)}
                    ORDER BY agmarknet_verified DESC, observation_count DESC, market_name ASC
                    LIMIT ?
                    """,
                    [*params, safe_limit],
                ).fetchall()
                return [
                    {
                        "canonical_market_id": str(r["market_id"]),
                        "market_name": str(r["market_name"]),
                        "state": str(r["admin_level_1"] or ""),
                        "district": str(r["admin_level_2"] or ""),
                        "country_iso2": str(r["country_iso2"] or "IN"),
                        "lat": float(r["lat"]) if r["lat"] is not None else None,
                        "lng": float(r["lng"]) if r["lng"] is not None else None,
                        "coordinates_verified": bool(r["lat"] is not None and r["lng"] is not None),
                        "coordinate_granularity": str(r["coordinate_granularity"] or "unverified"),
                        "agmarknet_verified": bool(r["agmarknet_verified"]),
                        "observation_count": int(r["observation_count"] or 0),
                    }
                    for r in rows
                ]
            finally:
                conn.close()
        return []

    def resolve_canonical_crop(
        self,
        crop_id: str,
        *,
        variety: str = "",
        grade: str = "",
        market_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        raw = str(crop_id or "").strip()
        if not raw:
            raise ValueError("canonical_crop_id is required.")

        crop_obj = self.crop_registry.get_crop(raw) or self.crop_registry.resolve_crop(raw)
        if crop_obj is None:
            raise ValueError(f"Unknown canonical crop '{raw}'. Only verified canonical registry crops may be saved.")

        var_clean = str(variety or "").strip()
        grd_clean = str(grade or "").strip()

        if (var_clean or grd_clean) and self.market_db_path.exists():
            conn = self._open_market_ro()
            try:
                clauses = ["canonical_crop_id = ?", "verification_status = 'verified_official'"]
                params: List[Any] = [crop_obj.crop_id]
                if market_id:
                    clauses.append("canonical_market_id = ?")
                    params.append(market_id)
                if var_clean:
                    clauses.append("LOWER(COALESCE(variety, '')) = LOWER(?)")
                    params.append(var_clean)
                if grd_clean:
                    clauses.append("LOWER(COALESCE(grade, '')) = LOWER(?)")
                    params.append(grd_clean)
                cnt = conn.execute(
                    f"SELECT COUNT(*) FROM market_observations WHERE {' AND '.join(clauses)}",
                    params,
                ).fetchone()[0]
                if cnt == 0:
                    raise ValueError(
                        f"Unsupported variety/grade ('{var_clean}' / '{grd_clean}') for crop '{crop_obj.display_name}'"
                        + (f" at market '{market_id}'." if market_id else " in verified observations.")
                    )
            finally:
                conn.close()

        return {
            "canonical_crop_id": crop_obj.crop_id,
            "display_name": crop_obj.display_name,
            "category": crop_obj.category,
            "season": crop_obj.season,
            "mapping_status": crop_obj.mapping_status,
            "preferred_variety": var_clean,
            "preferred_grade": grd_clean,
        }

    def _get_latest_market_observation_summary(
        self, canonical_market_id: str, crop_id: str = "", variety: str = "", grade: str = ""
    ) -> Optional[Dict[str, Any]]:
        if not crop_id or not self.market_db_path.exists():
            return None
        conn = self._open_market_ro()
        try:
            clauses = [
                "canonical_market_id = ?",
                "canonical_crop_id = ?",
                "verification_status = 'verified_official'",
            ]
            params: List[Any] = [canonical_market_id, crop_id]
            if variety:
                clauses.append("LOWER(COALESCE(variety, '')) = LOWER(?)")
                params.append(variety)
            if grade:
                clauses.append("LOWER(COALESCE(grade, '')) = LOWER(?)")
                params.append(grade)
            row = conn.execute(
                f"""
                SELECT arrival_date, modal_price, price_unit, variety, grade, source_name
                FROM market_observations
                WHERE {' AND '.join(clauses)}
                ORDER BY arrival_date DESC
                LIMIT 1
                """,
                params,
            ).fetchone()
            if row is None:
                return None
            return {
                "arrival_date": str(row["arrival_date"]),
                "modal_price": float(row["modal_price"]),
                "price_unit": str(row["price_unit"] or "INR/quintal"),
                "variety": str(row["variety"] or ""),
                "grade": str(row["grade"] or ""),
                "source_name": str(row["source_name"] or "AGMARKNET"),
            }
        finally:
            conn.close()

    # -------------------------------------------------------------------------
    # Saved Markets (User-Owned)
    # -------------------------------------------------------------------------

    def list_saved_markets(self, user_id: str) -> List[Dict[str, Any]]:
        with self.db.connect(write=False) as conn:
            rows = conn.execute(
                """
                SELECT id, user_id, canonical_market_id, followed_crop_id, preferred_variety,
                       preferred_grade, notes, display_order, created_at, updated_at
                FROM user_saved_markets
                WHERE user_id = ?
                ORDER BY display_order ASC, updated_at DESC
                """,
                (user_id,),
            ).fetchall()
        return [self._enrich_saved_market_row(r) for r in rows]

    def get_saved_market_owner(self, record_id: str) -> Optional[str]:
        with self.db.connect(write=False) as conn:
            row = conn.execute("SELECT user_id FROM user_saved_markets WHERE id = ?", (record_id,)).fetchone()
        return str(row["user_id"]) if row is not None else None

    def get_saved_market_detail(self, record_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        with self.db.connect(write=False) as conn:
            row = conn.execute(
                """
                SELECT id, user_id, canonical_market_id, followed_crop_id, preferred_variety,
                       preferred_grade, notes, display_order, created_at, updated_at
                FROM user_saved_markets
                WHERE id = ? AND user_id = ?
                """,
                (record_id, user_id),
            ).fetchone()
        return self._enrich_saved_market_row(row) if row is not None else None

    def add_saved_market(self, user_id: str, req: SavedMarketCreateRequest) -> Dict[str, Any]:
        mkt = self.resolve_canonical_market(req.canonical_market_id)
        resolved_crop_id = ""
        if req.followed_crop_id:
            crop_meta = self.resolve_canonical_crop(
                req.followed_crop_id,
                variety=req.preferred_variety,
                grade=req.preferred_grade,
                market_id=mkt["canonical_market_id"],
            )
            resolved_crop_id = crop_meta["canonical_crop_id"]
        elif req.preferred_variety or req.preferred_grade:
            raise ValueError("Specify followed_crop_id when saving preferred_variety or preferred_grade for a market.")

        now_iso = datetime.now(timezone.utc).isoformat()
        rec_id = f"smkt_{uuid.uuid4().hex[:16]}"
        with self.db.connect(write=True) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM user_saved_markets WHERE user_id = ?",
                (user_id,),
            ).fetchone()[0]
            if count >= MAX_SAVED_MARKETS_PER_USER:
                raise ValueError(f"Maximum of {MAX_SAVED_MARKETS_PER_USER} saved markets per user reached.")
            dup = conn.execute(
                """
                SELECT id FROM user_saved_markets
                WHERE user_id = ? AND canonical_market_id = ? AND followed_crop_id = ?
                  AND preferred_variety = ? AND preferred_grade = ?
                """,
                (
                    user_id,
                    mkt["canonical_market_id"],
                    resolved_crop_id,
                    req.preferred_variety,
                    req.preferred_grade,
                ),
            ).fetchone()
            if dup is not None:
                raise DuplicateWorkspaceItemError("This market and commodity context is already saved.")
            next_order = int(
                conn.execute(
                    "SELECT COALESCE(MAX(display_order), -1) + 1 FROM user_saved_markets WHERE user_id = ?",
                    (user_id,),
                ).fetchone()[0]
            )
            conn.execute(
                """
                INSERT INTO user_saved_markets (
                    id, user_id, canonical_market_id, followed_crop_id, preferred_variety,
                    preferred_grade, notes, display_order, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec_id,
                    user_id,
                    mkt["canonical_market_id"],
                    resolved_crop_id,
                    req.preferred_variety,
                    req.preferred_grade,
                    req.notes,
                    next_order,
                    now_iso,
                    now_iso,
                ),
            )
        return self.get_saved_market_detail(rec_id, user_id)  # type: ignore[return-value]

    def update_saved_market(
        self, record_id: str, user_id: str, req: SavedMarketUpdateRequest
    ) -> Optional[Dict[str, Any]]:
        with self.db.connect(write=True) as conn:
            cur = conn.execute(
                "SELECT * FROM user_saved_markets WHERE id = ? AND user_id = ?",
                (record_id, user_id),
            ).fetchone()
            if cur is None:
                return None

            next_crop = (
                str(req.followed_crop_id).strip()
                if req.followed_crop_id is not None
                else str(cur["followed_crop_id"])
            )
            next_var = (
                str(req.preferred_variety).strip()
                if req.preferred_variety is not None
                else str(cur["preferred_variety"])
            )
            next_grd = (
                str(req.preferred_grade).strip()
                if req.preferred_grade is not None
                else str(cur["preferred_grade"])
            )
            next_notes = _clean_text(req.notes, max_len=240) if req.notes is not None else str(cur["notes"])

            if next_crop:
                crop_meta = self.resolve_canonical_crop(
                    next_crop,
                    variety=next_var,
                    grade=next_grd,
                    market_id=str(cur["canonical_market_id"]),
                )
                next_crop = crop_meta["canonical_crop_id"]
            elif next_var or next_grd:
                raise ValueError("Specify followed_crop_id when setting preferred_variety or preferred_grade.")

            dup = conn.execute(
                """
                SELECT id FROM user_saved_markets
                WHERE user_id = ? AND canonical_market_id = ? AND followed_crop_id = ?
                  AND preferred_variety = ? AND preferred_grade = ? AND id != ?
                """,
                (user_id, cur["canonical_market_id"], next_crop, next_var, next_grd, record_id),
            ).fetchone()
            if dup is not None:
                raise DuplicateWorkspaceItemError("Duplicate market and commodity context already exists.")

            now_iso = datetime.now(timezone.utc).isoformat()
            conn.execute(
                """
                UPDATE user_saved_markets
                SET followed_crop_id = ?, preferred_variety = ?, preferred_grade = ?, notes = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (next_crop, next_var, next_grd, next_notes, now_iso, record_id, user_id),
            )
        return self.get_saved_market_detail(record_id, user_id)

    def reorder_saved_markets(self, user_id: str, ordered_ids: List[str]) -> List[Dict[str, Any]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db.connect(write=True) as conn:
            existing_rows = conn.execute(
                "SELECT id FROM user_saved_markets WHERE user_id = ? ORDER BY display_order ASC",
                (user_id,),
            ).fetchall()
            existing_ids = [str(r["id"]) for r in existing_rows]
            existing_set = set(existing_ids)
            if len(ordered_ids) != len(set(ordered_ids)):
                raise ValueError("Duplicate IDs supplied in ordered_ids.")
            for rid in ordered_ids:
                if rid not in existing_set:
                    raise ValueError(f"Saved market '{rid}' not found for current user.")
            remaining = [eid for eid in existing_ids if eid not in set(ordered_ids)]
            final_order = [*ordered_ids, *remaining]
            for pos, rid in enumerate(final_order):
                conn.execute(
                    "UPDATE user_saved_markets SET display_order = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                    (pos, now_iso, rid, user_id),
                )
        return self.list_saved_markets(user_id)

    def delete_saved_market(self, record_id: str, user_id: str) -> bool:
        with self.db.connect(write=True) as conn:
            cur = conn.execute(
                "SELECT id FROM user_saved_markets WHERE id = ? AND user_id = ?",
                (record_id, user_id),
            ).fetchone()
            if cur is None:
                return False
            conn.execute("DELETE FROM user_saved_markets WHERE id = ? AND user_id = ?", (record_id, user_id))
        return True

    def _enrich_saved_market_row(self, row: Any) -> Dict[str, Any]:
        cid = str(row["canonical_market_id"])
        try:
            mkt_meta = self.resolve_canonical_market(cid)
        except ValueError:
            mkt_meta = {
                "canonical_market_id": cid,
                "market_name": cid,
                "state": "",
                "district": "",
                "country_iso2": "IN",
                "lat": None,
                "lng": None,
                "coordinates_verified": False,
                "coordinate_granularity": "unverified",
                "agmarknet_verified": False,
                "observation_count": 0,
                "verification_status": "unavailable",
            }
        crop_id = str(row["followed_crop_id"] or "")
        crop_obj = self.crop_registry.get_crop(crop_id) if crop_id else None
        latest_obs = self._get_latest_market_observation_summary(
            cid,
            crop_id=crop_id,
            variety=str(row["preferred_variety"] or ""),
            grade=str(row["preferred_grade"] or ""),
        )
        return {
            "id": str(row["id"]),
            "canonical_market_id": cid,
            "market": mkt_meta,
            "followed_crop_id": crop_id,
            "followed_crop_name": crop_obj.display_name if crop_obj else None,
            "preferred_variety": str(row["preferred_variety"] or ""),
            "preferred_grade": str(row["preferred_grade"] or ""),
            "notes": str(row["notes"] or ""),
            "display_order": int(row["display_order"]),
            "latest_observed_snapshot": latest_obs,
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    # -------------------------------------------------------------------------
    # My Crops (User-Owned)
    # -------------------------------------------------------------------------

    def list_saved_crops(self, user_id: str) -> List[Dict[str, Any]]:
        with self.db.connect(write=False) as conn:
            rows = conn.execute(
                """
                SELECT id, user_id, canonical_crop_id, preferred_variety, preferred_grade,
                       is_default, display_order, created_at, updated_at
                FROM user_saved_crops
                WHERE user_id = ?
                ORDER BY display_order ASC, updated_at DESC
                """,
                (user_id,),
            ).fetchall()
        return [self._format_saved_crop_row(r) for r in rows]

    def get_saved_crop_owner(self, record_id: str) -> Optional[str]:
        with self.db.connect(write=False) as conn:
            row = conn.execute("SELECT user_id FROM user_saved_crops WHERE id = ?", (record_id,)).fetchone()
        return str(row["user_id"]) if row is not None else None

    def add_saved_crop(self, user_id: str, req: SavedCropCreateRequest) -> Dict[str, Any]:
        meta = self.resolve_canonical_crop(
            req.canonical_crop_id,
            variety=req.preferred_variety,
            grade=req.preferred_grade,
        )
        now_iso = datetime.now(timezone.utc).isoformat()
        rec_id = f"scrop_{uuid.uuid4().hex[:16]}"
        with self.db.connect(write=True) as conn:
            count = conn.execute("SELECT COUNT(*) FROM user_saved_crops WHERE user_id = ?", (user_id,)).fetchone()[0]
            if count >= MAX_SAVED_CROPS_PER_USER:
                raise ValueError(f"Maximum of {MAX_SAVED_CROPS_PER_USER} saved crops per user reached.")
            dup = conn.execute(
                """
                SELECT id FROM user_saved_crops
                WHERE user_id = ? AND canonical_crop_id = ? AND preferred_variety = ? AND preferred_grade = ?
                """,
                (user_id, meta["canonical_crop_id"], meta["preferred_variety"], meta["preferred_grade"]),
            ).fetchone()
            if dup is not None:
                raise DuplicateWorkspaceItemError("This crop and variety/grade context is already saved.")
            if req.is_default:
                conn.execute("UPDATE user_saved_crops SET is_default = 0 WHERE user_id = ?", (user_id,))
            next_order = int(
                conn.execute(
                    "SELECT COALESCE(MAX(display_order), -1) + 1 FROM user_saved_crops WHERE user_id = ?",
                    (user_id,),
                ).fetchone()[0]
            )
            conn.execute(
                """
                INSERT INTO user_saved_crops (
                    id, user_id, canonical_crop_id, preferred_variety, preferred_grade,
                    is_default, display_order, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec_id,
                    user_id,
                    meta["canonical_crop_id"],
                    meta["preferred_variety"],
                    meta["preferred_grade"],
                    1 if req.is_default else 0,
                    next_order,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM user_saved_crops WHERE id = ?", (rec_id,)).fetchone()
        return self._format_saved_crop_row(row)

    def update_saved_crop(
        self, record_id: str, user_id: str, req: SavedCropUpdateRequest
    ) -> Optional[Dict[str, Any]]:
        with self.db.connect(write=True) as conn:
            cur = conn.execute(
                "SELECT * FROM user_saved_crops WHERE id = ? AND user_id = ?",
                (record_id, user_id),
            ).fetchone()
            if cur is None:
                return None

            next_var = (
                str(req.preferred_variety).strip()
                if req.preferred_variety is not None
                else str(cur["preferred_variety"])
            )
            next_grd = (
                str(req.preferred_grade).strip()
                if req.preferred_grade is not None
                else str(cur["preferred_grade"])
            )
            meta = self.resolve_canonical_crop(
                str(cur["canonical_crop_id"]),
                variety=next_var,
                grade=next_grd,
            )
            dup = conn.execute(
                """
                SELECT id FROM user_saved_crops
                WHERE user_id = ? AND canonical_crop_id = ? AND preferred_variety = ? AND preferred_grade = ? AND id != ?
                """,
                (user_id, meta["canonical_crop_id"], meta["preferred_variety"], meta["preferred_grade"], record_id),
            ).fetchone()
            if dup is not None:
                raise DuplicateWorkspaceItemError("Duplicate saved crop and variety/grade already exists.")

            next_default = int(cur["is_default"])
            if req.is_default is True:
                conn.execute("UPDATE user_saved_crops SET is_default = 0 WHERE user_id = ?", (user_id,))
                next_default = 1
            elif req.is_default is False:
                next_default = 0

            now_iso = datetime.now(timezone.utc).isoformat()
            conn.execute(
                """
                UPDATE user_saved_crops
                SET preferred_variety = ?, preferred_grade = ?, is_default = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (meta["preferred_variety"], meta["preferred_grade"], next_default, now_iso, record_id, user_id),
            )
            row = conn.execute("SELECT * FROM user_saved_crops WHERE id = ?", (record_id,)).fetchone()
        return self._format_saved_crop_row(row)

    def set_default_crop(self, record_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        return self.update_saved_crop(record_id, user_id, SavedCropUpdateRequest(is_default=True))

    def reorder_saved_crops(self, user_id: str, ordered_ids: List[str]) -> List[Dict[str, Any]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db.connect(write=True) as conn:
            existing_rows = conn.execute(
                "SELECT id FROM user_saved_crops WHERE user_id = ? ORDER BY display_order ASC",
                (user_id,),
            ).fetchall()
            existing_ids = [str(r["id"]) for r in existing_rows]
            existing_set = set(existing_ids)
            if len(ordered_ids) != len(set(ordered_ids)):
                raise ValueError("Duplicate IDs supplied in ordered_ids.")
            for rid in ordered_ids:
                if rid not in existing_set:
                    raise ValueError(f"Saved crop '{rid}' not found for current user.")
            remaining = [eid for eid in existing_ids if eid not in set(ordered_ids)]
            for pos, rid in enumerate([*ordered_ids, *remaining]):
                conn.execute(
                    "UPDATE user_saved_crops SET display_order = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                    (pos, now_iso, rid, user_id),
                )
        return self.list_saved_crops(user_id)

    def delete_saved_crop(self, record_id: str, user_id: str) -> bool:
        with self.db.connect(write=True) as conn:
            cur = conn.execute(
                "SELECT id FROM user_saved_crops WHERE id = ? AND user_id = ?",
                (record_id, user_id),
            ).fetchone()
            if cur is None:
                return False
            conn.execute("DELETE FROM user_saved_crops WHERE id = ? AND user_id = ?", (record_id, user_id))
        return True

    def _format_saved_crop_row(self, row: Any) -> Dict[str, Any]:
        cid = str(row["canonical_crop_id"])
        crop_obj = self.crop_registry.get_crop(cid)
        return {
            "id": str(row["id"]),
            "canonical_crop_id": cid,
            "display_name": crop_obj.display_name if crop_obj else cid,
            "category": crop_obj.category if crop_obj else "",
            "season": crop_obj.season if crop_obj else "",
            "preferred_variety": str(row["preferred_variety"] or ""),
            "preferred_grade": str(row["preferred_grade"] or ""),
            "is_default": bool(row["is_default"]),
            "display_order": int(row["display_order"]),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    # -------------------------------------------------------------------------
    # Dashboard Personalization & Widget Registry (User-Owned)
    # -------------------------------------------------------------------------

    def get_default_dashboard_layout(self) -> Dict[str, Any]:
        return {
            "layout_version": 1,
            "is_customized": False,
            "widgets": [
                {
                    "widget_id": w["widget_id"],
                    "visible": bool(w["default_visible"]),
                    "title": w["title"],
                    "description": w["description"],
                    "data_source": w["data_source"],
                }
                for w in SUPPORTED_WIDGET_REGISTRY
            ],
            "display_prefs": {"density": "standard"},
            "widget_registry": list(SUPPORTED_WIDGET_REGISTRY),
            "updated_at": None,
        }

    def get_dashboard_layout(self, user_id: str) -> Dict[str, Any]:
        with self.db.connect(write=False) as conn:
            row = conn.execute(
                """
                SELECT user_id, layout_version, widgets_json, display_prefs_json, updated_at
                FROM user_dashboard_layouts
                WHERE user_id = ?
                """,
                (user_id,),
            ).fetchone()
        if row is None:
            return self.get_default_dashboard_layout()

        stored_widgets = json.loads(row["widgets_json"])
        widgets_out = []
        for item in stored_widgets:
            wid = str(item.get("widget_id") or "")
            if wid not in SUPPORTED_WIDGET_IDS:
                continue
            meta = WIDGET_META_BY_ID[wid]
            widgets_out.append(
                {
                    "widget_id": wid,
                    "visible": bool(item.get("visible", True)),
                    "title": meta["title"],
                    "description": meta["description"],
                    "data_source": meta["data_source"],
                }
            )
        prefs = json.loads(row["display_prefs_json"] or "{}")
        return {
            "layout_version": int(row["layout_version"]),
            "is_customized": True,
            "widgets": widgets_out,
            "display_prefs": prefs,
            "widget_registry": list(SUPPORTED_WIDGET_REGISTRY),
            "updated_at": str(row["updated_at"]),
        }

    def save_dashboard_layout(self, user_id: str, req: DashboardLayoutUpdateRequest) -> Dict[str, Any]:
        seen = set()
        validated_widgets: List[Dict[str, Any]] = []
        for item in req.widgets:
            wid = str(item.widget_id or "").strip()
            if wid not in SUPPORTED_WIDGET_IDS:
                raise ValueError(f"Unsupported dashboard widget_id: '{wid}'.")
            if wid in seen:
                raise ValueError(f"Duplicate dashboard widget_id '{wid}' is not allowed.")
            seen.add(wid)
            validated_widgets.append({"widget_id": wid, "visible": bool(item.visible)})

        if len(validated_widgets) > MAX_DASHBOARD_WIDGETS:
            raise ValueError(f"Dashboard layout exceeds maximum size of {MAX_DASHBOARD_WIDGETS} widgets.")

        safe_prefs: Dict[str, Any] = {}
        density = str(req.display_prefs.get("density") or "standard").strip().lower()
        if density not in {"standard", "compact"}:
            raise ValueError("display_prefs.density must be 'standard' or 'compact'.")
        safe_prefs["density"] = density

        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db.connect(write=True) as conn:
            cur = conn.execute(
                "SELECT layout_version FROM user_dashboard_layouts WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            next_version = (int(cur["layout_version"]) + 1) if cur is not None else 1
            conn.execute(
                """
                INSERT INTO user_dashboard_layouts (user_id, layout_version, widgets_json, display_prefs_json, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    layout_version = excluded.layout_version,
                    widgets_json = excluded.widgets_json,
                    display_prefs_json = excluded.display_prefs_json,
                    updated_at = excluded.updated_at
                """,
                (
                    user_id,
                    next_version,
                    json.dumps(validated_widgets, separators=(",", ":")),
                    json.dumps(safe_prefs, separators=(",", ":")),
                    now_iso,
                ),
            )
        return self.get_dashboard_layout(user_id)

    def reset_dashboard_layout(self, user_id: str) -> Dict[str, Any]:
        with self.db.connect(write=True) as conn:
            conn.execute("DELETE FROM user_dashboard_layouts WHERE user_id = ?", (user_id,))
        return self.get_default_dashboard_layout()

    # -------------------------------------------------------------------------
    # Recent Activity Tracking (Bounded, Deduplicated, Privacy-Conscious)
    # -------------------------------------------------------------------------

    def record_activity(self, user_id: str, req: RecentActivityCreateRequest) -> Dict[str, Any]:
        act = req.activity_type.strip().upper()
        expected_res_type = SUPPORTED_ACTIVITY_RESOURCE_PAIRS.get(act)
        if expected_res_type is None:
            raise ValueError(
                f"Unsupported activity_type '{req.activity_type}'. "
                f"Supported: {sorted(SUPPORTED_ACTIVITY_RESOURCE_PAIRS.keys())}"
            )
        res_type = req.resource_type.strip().lower()
        if res_type != expected_res_type:
            raise ValueError(
                f"resource_type for '{act}' must be '{expected_res_type}', got '{req.resource_type}'."
            )

        res_id = req.resource_id.strip()
        # Validate canonical resource identifiers & ownership
        if res_type in {"crop", "market_comparison"}:
            crop_meta = self.resolve_canonical_crop(res_id)
            res_id = crop_meta["canonical_crop_id"]
        elif res_type == "market":
            mkt_meta = self.resolve_canonical_market(res_id)
            res_id = mkt_meta["canonical_market_id"]
        elif res_type == "farm_economics_scenario":
            econ_store = FarmEconomicsScenarioStore(app_db=self.db)
            owner = econ_store.get_owner_user_id(res_id)
            if owner is None:
                raise LookupError("Referenced farm economics scenario not found.")
            if owner != user_id:
                raise PermissionError("Cannot track activity for another user's scenario.")

        safe_meta = _sanitize_activity_metadata(req.metadata)
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db.connect(write=True) as conn:
            existing = conn.execute(
                """
                SELECT id FROM user_recent_activity
                WHERE user_id = ? AND activity_type = ? AND resource_type = ? AND resource_id = ?
                """,
                (user_id, act, res_type, res_id),
            ).fetchone()
            if existing is not None:
                rec_id = str(existing["id"])
                conn.execute(
                    """
                    UPDATE user_recent_activity
                    SET metadata_json = ?, updated_at = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (json.dumps(safe_meta, separators=(",", ":")), now_iso, rec_id, user_id),
                )
            else:
                rec_id = f"act_{uuid.uuid4().hex[:16]}"
                conn.execute(
                    """
                    INSERT INTO user_recent_activity (
                        id, user_id, activity_type, resource_type, resource_id, metadata_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rec_id,
                        user_id,
                        act,
                        res_type,
                        res_id,
                        json.dumps(safe_meta, separators=(",", ":")),
                        now_iso,
                        now_iso,
                    ),
                )
            # Prune strictly beyond per-user retention limit
            conn.execute(
                """
                DELETE FROM user_recent_activity
                WHERE user_id = ? AND id NOT IN (
                    SELECT id FROM user_recent_activity
                    WHERE user_id = ?
                    ORDER BY updated_at DESC, created_at DESC
                    LIMIT ?
                )
                """,
                (user_id, user_id, self.max_recent_activity),
            )
            row = conn.execute("SELECT * FROM user_recent_activity WHERE id = ?", (rec_id,)).fetchone()
        return self._format_activity_row(row)

    def list_recent_activity(self, user_id: str, *, limit: int = 25) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(self.max_recent_activity, int(limit)))
        with self.db.connect(write=False) as conn:
            rows = conn.execute(
                """
                SELECT id, user_id, activity_type, resource_type, resource_id, metadata_json, created_at, updated_at
                FROM user_recent_activity
                WHERE user_id = ?
                ORDER BY updated_at DESC, created_at DESC
                LIMIT ?
                """,
                (user_id, safe_limit),
            ).fetchall()
        return [self._format_activity_row(r) for r in rows]

    def clear_recent_activity(self, user_id: str) -> int:
        with self.db.connect(write=True) as conn:
            cnt = int(
                conn.execute(
                    "SELECT COUNT(*) FROM user_recent_activity WHERE user_id = ?",
                    (user_id,),
                ).fetchone()[0]
            )
            conn.execute("DELETE FROM user_recent_activity WHERE user_id = ?", (user_id,))
        return cnt

    @staticmethod
    def _format_activity_row(row: Any) -> Dict[str, Any]:
        return {
            "id": str(row["id"]),
            "activity_type": str(row["activity_type"]),
            "resource_type": str(row["resource_type"]),
            "resource_id": str(row["resource_id"]),
            "metadata": json.loads(row["metadata_json"] or "{}"),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    # -------------------------------------------------------------------------
    # Unified Workspace Overview (References Existing Farm Economics Records)
    # -------------------------------------------------------------------------

    def get_workspace_overview(self, user_id: str, preferences: Dict[str, Any]) -> Dict[str, Any]:
        econ_store = FarmEconomicsScenarioStore(app_db=self.db)
        recent_scenarios_full = econ_store.list_for_user(user_id, limit=5, offset=0)
        # Reference IDs and lightweight summary only (no duplicated calculation payloads inside workspace tables)
        scenario_shortcuts = [
            {
                "id": sc["id"],
                "title": sc["title"],
                "crop_id": sc["crop_id"],
                "market_id": sc["market_id"],
                "calculation_status": sc["evaluation"].get("metrics", {}).get("calculation_status"),
                "net_estimated_return": sc["evaluation"].get("metrics", {}).get("net_estimated_return"),
                "currency": sc["scenario"].get("currency", "INR"),
                "updated_at": sc["updated_at"],
            }
            for sc in recent_scenarios_full
        ]
        return {
            "preferences": preferences,
            "saved_markets": self.list_saved_markets(user_id),
            "saved_crops": self.list_saved_crops(user_id),
            "dashboard_layout": self.get_dashboard_layout(user_id),
            "recent_activity": self.list_recent_activity(user_id),
            "recent_scenarios": scenario_shortcuts,
            "policy": {
                "max_saved_markets": MAX_SAVED_MARKETS_PER_USER,
                "max_saved_crops": MAX_SAVED_CROPS_PER_USER,
                "max_recent_activity": self.max_recent_activity,
                "max_dashboard_widgets": MAX_DASHBOARD_WIDGETS,
            },
        }
