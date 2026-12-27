"""
P1.5 Marketplace Preparation & Trade Workflows Service.

Internal agricultural trade preparation system backed by `agropulse_app.db` (v4).
This is NOT an authorized e-NAM transaction, bidding, escrow, or clearing platform.

Strict integrity & safety controls:
- Validates canonical crops (`crop_registry`), verified varieties/grades, and canonical
  markets (`agricultural_markets` / `mandi_registry`) via `WorkspacePersonalizationService`.
- Reuses canonical mass, price-unit, and currency rules from `economics_units`.
- Never invents buyer offers, market deductions, logistics quotes, warehouse capacity/WDRA status,
  or financial guarantees.
- Withholds net-realization calculations and offer profitability rankings whenever required
  deductions or logistics costs are unconfirmed/incomplete.
- Enforces user ownership (`user_id` derived exclusively from verified JWT; `extra="forbid"`).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import html
import json
import math
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from services.app_db import AppDatabase
from services.economics_units import (
    UnitConversionError,
    convert_amount_currency,
    convert_mass_to_quintals,
    convert_price_to_per_quintal,
    normalize_currency,
    normalize_mass_unit,
)
from services.workspace_service import WorkspacePersonalizationService


LOT_STATUSES = ("DRAFT", "READY", "DISPATCHED", "ARCHIVED")
DISPATCH_STATUSES = ("DRAFT", "READY", "DISPATCHED", "CANCELLED")
OFFER_STATUSES = ("OPEN", "ACCEPTED_DRAFT", "REJECTED", "EXPIRED")
WAREHOUSE_STATUSES = ("PLANNED", "STORED", "RELEASED", "CANCELLED")
LOGISTICS_CATEGORIES = (
    "transport",
    "loading",
    "unloading",
    "packaging",
    "handling",
    "storage",
    "other",
)

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean_text(val: Optional[str], max_len: int = 240) -> str:
    cleaned = _CONTROL_CHAR_RE.sub("", str(val or "").strip())
    return html.escape(cleaned[:max_len], quote=True)


def _clean_date(val: Optional[str], field_name: str, *, allow_blank: bool = True) -> str:
    raw = str(val or "").strip()
    if not raw:
        if allow_blank:
            return ""
        raise ValueError(f"{field_name} date is required (YYYY-MM-DD).")
    try:
        date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name} date '{raw}'; expected YYYY-MM-DD.") from exc
    return raw


# =============================================================================
# PYDANTIC REQUEST SCHEMAS (strict extra="forbid")
# =============================================================================


class ProduceLotCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical_crop_id: str = Field(..., min_length=1, max_length=80)
    variety: str = Field("", max_length=80)
    grade: str = Field("", max_length=80)
    quantity: float = Field(..., gt=0, le=10_000_000)
    quantity_unit: str = Field("quintal", min_length=1, max_length=32)
    harvest_date: str = Field("", max_length=32)
    quality_notes: str = Field("", max_length=300)
    canonical_market_id: str = Field("", max_length=160)
    farm_location: str = Field("", max_length=160)
    status: str = Field("DRAFT")

    @field_validator("canonical_crop_id", "variety", "grade", "canonical_market_id")
    @classmethod
    def strip_idents(cls, v: str) -> str:
        return _CONTROL_CHAR_RE.sub("", str(v or "").strip())

    @field_validator("quality_notes", "farm_location")
    @classmethod
    def sanitize_notes(cls, v: str) -> str:
        return _clean_text(v, max_len=300)

    @field_validator("harvest_date")
    @classmethod
    def val_harvest_date(cls, v: str) -> str:
        return _clean_date(v, "harvest_date", allow_blank=True)

    @field_validator("status")
    @classmethod
    def val_status(cls, v: str) -> str:
        cleaned = str(v or "DRAFT").strip().upper()
        if cleaned not in LOT_STATUSES:
            raise ValueError(f"Lot status must be one of {list(LOT_STATUSES)}")
        return cleaned

    @field_validator("quantity")
    @classmethod
    def val_qty(cls, v: float) -> float:
        if not math.isfinite(v) or v <= 0:
            raise ValueError("quantity must be finite and > 0.")
        return float(v)


class ProduceLotUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variety: Optional[str] = Field(None, max_length=80)
    grade: Optional[str] = Field(None, max_length=80)
    quantity: Optional[float] = Field(None, gt=0, le=10_000_000)
    quantity_unit: Optional[str] = Field(None, min_length=1, max_length=32)
    harvest_date: Optional[str] = Field(None, max_length=32)
    quality_notes: Optional[str] = Field(None, max_length=300)
    canonical_market_id: Optional[str] = Field(None, max_length=160)
    farm_location: Optional[str] = Field(None, max_length=160)
    status: Optional[str] = None


class DispatchNoteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lot_id: str = Field(..., min_length=3, max_length=64)
    source_location: str = Field(..., min_length=2, max_length=160)
    destination_location: str = Field(..., min_length=2, max_length=160)
    destination_market_id: str = Field("", max_length=160)
    dispatch_quantity: float = Field(..., gt=0, le=10_000_000)
    quantity_unit: str = Field("quintal", min_length=1, max_length=32)
    planned_dispatch_date: str = Field(..., min_length=10, max_length=32)
    vehicle_details: str = Field("", max_length=200)
    packaging_notes: str = Field("", max_length=200)
    handling_notes: str = Field("", max_length=200)
    status: str = Field("DRAFT")

    @field_validator("lot_id", "destination_market_id")
    @classmethod
    def clean_id_fields(cls, v: str) -> str:
        return _CONTROL_CHAR_RE.sub("", str(v or "").strip())

    @field_validator("source_location", "destination_location", "vehicle_details", "packaging_notes", "handling_notes")
    @classmethod
    def clean_text_fields(cls, v: str) -> str:
        return _clean_text(v, max_len=200)

    @field_validator("planned_dispatch_date")
    @classmethod
    def val_dispatch_date(cls, v: str) -> str:
        return _clean_date(v, "planned_dispatch_date", allow_blank=False)

    @field_validator("status")
    @classmethod
    def val_dispatch_status(cls, v: str) -> str:
        cleaned = str(v or "DRAFT").strip().upper()
        if cleaned not in DISPATCH_STATUSES:
            raise ValueError(f"Dispatch status must be one of {list(DISPATCH_STATUSES)}")
        return cleaned


class DispatchNoteUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_location: Optional[str] = Field(None, min_length=2, max_length=160)
    destination_location: Optional[str] = Field(None, min_length=2, max_length=160)
    destination_market_id: Optional[str] = Field(None, max_length=160)
    dispatch_quantity: Optional[float] = Field(None, gt=0, le=10_000_000)
    quantity_unit: Optional[str] = Field(None, min_length=1, max_length=32)
    planned_dispatch_date: Optional[str] = Field(None, max_length=32)
    vehicle_details: Optional[str] = Field(None, max_length=200)
    packaging_notes: Optional[str] = Field(None, max_length=200)
    handling_notes: Optional[str] = Field(None, max_length=200)
    status: Optional[str] = None


class OfferDeductionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(..., min_length=1, max_length=100)
    amount: float = Field(..., ge=0, le=100_000_000)
    currency: str = Field("INR", min_length=3, max_length=8)

    @field_validator("label")
    @classmethod
    def clean_lbl(cls, v: str) -> str:
        return _clean_text(v, max_len=100)

    @field_validator("currency")
    @classmethod
    def val_curr(cls, v: str) -> str:
        return normalize_currency(v)


class BuyerOfferCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lot_id: str = Field(..., min_length=3, max_length=64)
    buyer_reference: str = Field(..., min_length=1, max_length=120)
    offered_price: float = Field(..., gt=0, le=10_000_000)
    price_unit: str = Field("INR/quintal", min_length=3, max_length=40)
    currency: str = Field("INR", min_length=3, max_length=8)
    offered_quantity: float = Field(..., gt=0, le=10_000_000)
    quantity_unit: str = Field("quintal", min_length=1, max_length=32)
    offer_date: str = Field(..., min_length=10, max_length=32)
    valid_until: str = Field("", max_length=32)
    deductions: List[OfferDeductionItem] = Field(default_factory=list, max_length=20)
    conditions_notes: str = Field("", max_length=240)
    deductions_confirmed: bool = Field(False)
    reference_market_id: str = Field("", max_length=160)
    status: str = Field("OPEN")

    @field_validator("lot_id", "reference_market_id")
    @classmethod
    def clean_ids(cls, v: str) -> str:
        return _CONTROL_CHAR_RE.sub("", str(v or "").strip())

    @field_validator("buyer_reference", "conditions_notes")
    @classmethod
    def clean_txt(cls, v: str) -> str:
        return _clean_text(v, max_len=240)

    @field_validator("currency")
    @classmethod
    def val_curr(cls, v: str) -> str:
        return normalize_currency(v)

    @field_validator("offer_date")
    @classmethod
    def val_off_date(cls, v: str) -> str:
        return _clean_date(v, "offer_date", allow_blank=False)

    @field_validator("valid_until")
    @classmethod
    def val_until_date(cls, v: str) -> str:
        return _clean_date(v, "valid_until", allow_blank=True)

    @field_validator("status")
    @classmethod
    def val_stat(cls, v: str) -> str:
        cleaned = str(v or "OPEN").strip().upper()
        if cleaned not in OFFER_STATUSES:
            raise ValueError(f"Offer status must be one of {list(OFFER_STATUSES)}")
        return cleaned


class LogisticsCostLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str = Field(..., min_length=2, max_length=40)
    description: str = Field("", max_length=160)
    amount: float = Field(..., ge=0, le=100_000_000)
    currency: str = Field("INR", min_length=3, max_length=8)

    @field_validator("category")
    @classmethod
    def val_cat(cls, v: str) -> str:
        cleaned = str(v or "").strip().lower()
        if cleaned not in LOGISTICS_CATEGORIES:
            raise ValueError(f"Logistics category must be one of {list(LOGISTICS_CATEGORIES)}")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_desc(cls, v: str) -> str:
        return _clean_text(v, max_len=160)

    @field_validator("currency")
    @classmethod
    def val_curr(cls, v: str) -> str:
        return normalize_currency(v)


class LogisticsPlanCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lot_id: str = Field(..., min_length=3, max_length=64)
    title: str = Field(..., min_length=1, max_length=120)
    currency: str = Field("INR", min_length=3, max_length=8)
    costs: List[LogisticsCostLine] = Field(default_factory=list, max_length=25)
    costs_complete: bool = Field(False)
    notes: str = Field("", max_length=240)

    @field_validator("lot_id")
    @classmethod
    def clean_lid(cls, v: str) -> str:
        return _CONTROL_CHAR_RE.sub("", str(v or "").strip())

    @field_validator("title", "notes")
    @classmethod
    def clean_t(cls, v: str) -> str:
        return _clean_text(v, max_len=240)

    @field_validator("currency")
    @classmethod
    def val_curr(cls, v: str) -> str:
        return normalize_currency(v)


class WarehousePlanCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lot_id: str = Field(..., min_length=3, max_length=64)
    warehouse_name: str = Field(..., min_length=1, max_length=140)
    warehouse_location: str = Field("", max_length=160)
    planned_quantity: float = Field(..., gt=0, le=10_000_000)
    quantity_unit: str = Field("quintal", min_length=1, max_length=32)
    duration_days: int = Field(..., ge=1, le=1825)
    storage_conditions: str = Field("", max_length=240)
    estimated_charge: Optional[float] = Field(None, ge=0, le=100_000_000)
    currency: str = Field("INR", min_length=3, max_length=8)
    charge_basis: str = Field("", max_length=120)
    status: str = Field("PLANNED")

    @field_validator("lot_id")
    @classmethod
    def clean_lid(cls, v: str) -> str:
        return _CONTROL_CHAR_RE.sub("", str(v or "").strip())

    @field_validator("warehouse_name", "warehouse_location", "storage_conditions", "charge_basis")
    @classmethod
    def clean_tx(cls, v: str) -> str:
        return _clean_text(v, max_len=240)

    @field_validator("currency")
    @classmethod
    def val_curr(cls, v: str) -> str:
        return normalize_currency(v)

    @field_validator("status")
    @classmethod
    def val_st(cls, v: str) -> str:
        cleaned = str(v or "PLANNED").strip().upper()
        if cleaned not in WAREHOUSE_STATUSES:
            raise ValueError(f"Warehouse plan status must be one of {list(WAREHOUSE_STATUSES)}")
        return cleaned

    @model_validator(mode="after")
    def val_finite(self) -> "WarehousePlanCreateRequest":
        if self.estimated_charge is not None and not math.isfinite(self.estimated_charge):
            raise ValueError("estimated_charge must be finite.")
        return self


# =============================================================================
# MARKETPLACE PREPARATION SERVICE
# =============================================================================


class MarketplacePrepService:
    """User-owned internal trade preparation workflow service."""

    def __init__(self, *, app_db: AppDatabase, market_db_path: Optional[Path] = None) -> None:
        self.db = app_db
        self.ws = WorkspacePersonalizationService(app_db=app_db, market_db_path=market_db_path)

    # -------------------------------------------------------------------------
    # Ownership & Lookup Helpers
    # -------------------------------------------------------------------------

    def _get_record_owner(self, table: str, record_id: str) -> Optional[str]:
        if table not in {
            "marketplace_produce_lots",
            "marketplace_dispatch_notes",
            "marketplace_buyer_offers",
            "marketplace_logistics_plans",
            "marketplace_warehouse_plans",
        }:
            raise ValueError("Invalid table lookup.")
        with self.db.connect(write=False) as conn:
            row = conn.execute(f"SELECT user_id FROM {table} WHERE id = ?", (record_id,)).fetchone()
        return str(row["user_id"]) if row is not None else None

    def get_lot_owner(self, lot_id: str) -> Optional[str]:
        return self._get_record_owner("marketplace_produce_lots", lot_id)

    def get_dispatch_owner(self, dispatch_id: str) -> Optional[str]:
        return self._get_record_owner("marketplace_dispatch_notes", dispatch_id)

    def get_offer_owner(self, offer_id: str) -> Optional[str]:
        return self._get_record_owner("marketplace_buyer_offers", offer_id)

    def get_logistics_owner(self, plan_id: str) -> Optional[str]:
        return self._get_record_owner("marketplace_logistics_plans", plan_id)

    def get_warehouse_owner(self, plan_id: str) -> Optional[str]:
        return self._get_record_owner("marketplace_warehouse_plans", plan_id)

    def _assert_lot_owned_in_conn(self, conn: Any, lot_id: str, user_id: str) -> Any:
        row = conn.execute("SELECT * FROM marketplace_produce_lots WHERE id = ?", (lot_id,)).fetchone()
        if row is None:
            raise LookupError("Referenced produce lot not found.")
        if str(row["user_id"]) != user_id:
            raise PermissionError("You do not have access to this produce lot.")
        return row

    # -------------------------------------------------------------------------
    # 1. Produce Lots
    # -------------------------------------------------------------------------

    def list_lots(self, user_id: str, *, include_archived: bool = False) -> List[Dict[str, Any]]:
        where = "WHERE user_id = ?" if include_archived else "WHERE user_id = ? AND status != 'ARCHIVED'"
        with self.db.connect(write=False) as conn:
            rows = conn.execute(
                f"SELECT * FROM marketplace_produce_lots {where} ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
        return [self._format_lot(r) for r in rows]

    def get_lot(self, lot_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        with self.db.connect(write=False) as conn:
            row = conn.execute(
                "SELECT * FROM marketplace_produce_lots WHERE id = ? AND user_id = ?",
                (lot_id, user_id),
            ).fetchone()
        return self._format_lot(row) if row is not None else None

    def create_lot(self, user_id: str, req: ProduceLotCreateRequest) -> Dict[str, Any]:
        mkt_id = ""
        if req.canonical_market_id:
            mkt = self.ws.resolve_canonical_market(req.canonical_market_id)
            mkt_id = mkt["canonical_market_id"]

        crop_meta = self.ws.resolve_canonical_crop(
            req.canonical_crop_id,
            variety=req.variety,
            grade=req.grade,
            market_id=mkt_id or None,
        )
        norm_unit = normalize_mass_unit(req.quantity_unit)
        norm_qtl = convert_mass_to_quintals(req.quantity, norm_unit)
        lot_id = f"lot_{uuid.uuid4().hex[:16]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db.connect(write=True) as conn:
            conn.execute(
                """
                INSERT INTO marketplace_produce_lots (
                    id, user_id, canonical_crop_id, crop_display_name, variety, grade,
                    quantity, quantity_unit, normalized_quintals, harvest_date, quality_notes,
                    canonical_market_id, farm_location, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lot_id,
                    user_id,
                    crop_meta["canonical_crop_id"],
                    crop_meta["display_name"],
                    crop_meta["preferred_variety"],
                    crop_meta["preferred_grade"],
                    round(req.quantity, 4),
                    norm_unit,
                    norm_qtl,
                    req.harvest_date,
                    req.quality_notes,
                    mkt_id,
                    req.farm_location,
                    req.status,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM marketplace_produce_lots WHERE id = ?", (lot_id,)).fetchone()
        return self._format_lot(row)

    def update_lot(self, lot_id: str, user_id: str, req: ProduceLotUpdateRequest) -> Optional[Dict[str, Any]]:
        with self.db.connect(write=True) as conn:
            cur = conn.execute(
                "SELECT * FROM marketplace_produce_lots WHERE id = ? AND user_id = ?",
                (lot_id, user_id),
            ).fetchone()
            if cur is None:
                return None

            next_mkt = (
                str(req.canonical_market_id).strip()
                if req.canonical_market_id is not None
                else str(cur["canonical_market_id"])
            )
            if next_mkt:
                next_mkt = self.ws.resolve_canonical_market(next_mkt)["canonical_market_id"]

            next_var = str(req.variety).strip() if req.variety is not None else str(cur["variety"])
            next_grd = str(req.grade).strip() if req.grade is not None else str(cur["grade"])
            crop_meta = self.ws.resolve_canonical_crop(
                str(cur["canonical_crop_id"]),
                variety=next_var,
                grade=next_grd,
                market_id=next_mkt or None,
            )

            next_qty = float(req.quantity) if req.quantity is not None else float(cur["quantity"])
            if not math.isfinite(next_qty) or next_qty <= 0:
                raise ValueError("quantity must be finite and > 0.")
            next_unit = normalize_mass_unit(req.quantity_unit if req.quantity_unit is not None else str(cur["quantity_unit"]))
            norm_qtl = convert_mass_to_quintals(next_qty, next_unit)

            next_hdate = _clean_date(req.harvest_date, "harvest_date") if req.harvest_date is not None else str(cur["harvest_date"])
            next_notes = _clean_text(req.quality_notes, 300) if req.quality_notes is not None else str(cur["quality_notes"])
            next_loc = _clean_text(req.farm_location, 160) if req.farm_location is not None else str(cur["farm_location"])
            next_status = str(req.status).strip().upper() if req.status is not None else str(cur["status"])
            if next_status not in LOT_STATUSES:
                raise ValueError(f"Lot status must be one of {list(LOT_STATUSES)}")

            now_iso = datetime.now(timezone.utc).isoformat()
            conn.execute(
                """
                UPDATE marketplace_produce_lots
                SET variety = ?, grade = ?, quantity = ?, quantity_unit = ?, normalized_quintals = ?,
                    harvest_date = ?, quality_notes = ?, canonical_market_id = ?, farm_location = ?,
                    status = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    crop_meta["preferred_variety"],
                    crop_meta["preferred_grade"],
                    round(next_qty, 4),
                    next_unit,
                    norm_qtl,
                    next_hdate,
                    next_notes,
                    next_mkt,
                    next_loc,
                    next_status,
                    now_iso,
                    lot_id,
                    user_id,
                ),
            )
            row = conn.execute("SELECT * FROM marketplace_produce_lots WHERE id = ?", (lot_id,)).fetchone()
        return self._format_lot(row)

    def delete_lot(self, lot_id: str, user_id: str) -> bool:
        with self.db.connect(write=True) as conn:
            cur = conn.execute("SELECT id FROM marketplace_produce_lots WHERE id = ? AND user_id = ?", (lot_id, user_id)).fetchone()
            if cur is None:
                return False
            conn.execute("DELETE FROM marketplace_produce_lots WHERE id = ? AND user_id = ?", (lot_id, user_id))
        return True

    @staticmethod
    def _format_lot(row: Any) -> Dict[str, Any]:
        return {
            "id": str(row["id"]),
            "canonical_crop_id": str(row["canonical_crop_id"]),
            "crop_display_name": str(row["crop_display_name"]),
            "variety": str(row["variety"] or ""),
            "grade": str(row["grade"] or ""),
            "quantity": float(row["quantity"]),
            "quantity_unit": str(row["quantity_unit"]),
            "normalized_quintals": float(row["normalized_quintals"]),
            "harvest_date": str(row["harvest_date"] or ""),
            "quality_notes": str(row["quality_notes"] or ""),
            "canonical_market_id": str(row["canonical_market_id"] or ""),
            "farm_location": str(row["farm_location"] or ""),
            "status": str(row["status"]),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    # -------------------------------------------------------------------------
    # 2. Internal Dispatch Preparation Notes
    # -------------------------------------------------------------------------

    def list_dispatches(self, user_id: str, *, lot_id: Optional[str] = None) -> List[Dict[str, Any]]:
        clauses = ["user_id = ?"]
        params: List[Any] = [user_id]
        if lot_id:
            clauses.append("lot_id = ?")
            params.append(lot_id)
        with self.db.connect(write=False) as conn:
            rows = conn.execute(
                f"SELECT * FROM marketplace_dispatch_notes WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC",
                params,
            ).fetchall()
        return [self._format_dispatch(r) for r in rows]

    def create_dispatch(self, user_id: str, req: DispatchNoteCreateRequest) -> Dict[str, Any]:
        dest_mkt_id = ""
        if req.destination_market_id:
            dest_mkt_id = self.ws.resolve_canonical_market(req.destination_market_id)["canonical_market_id"]
        norm_unit = normalize_mass_unit(req.quantity_unit)
        norm_qtl = convert_mass_to_quintals(req.dispatch_quantity, norm_unit)
        disp_id = f"disp_{uuid.uuid4().hex[:16]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db.connect(write=True) as conn:
            self._assert_lot_owned_in_conn(conn, req.lot_id, user_id)
            conn.execute(
                """
                INSERT INTO marketplace_dispatch_notes (
                    id, user_id, lot_id, source_location, destination_location, destination_market_id,
                    dispatch_quantity, quantity_unit, normalized_quintals, planned_dispatch_date,
                    vehicle_details, packaging_notes, handling_notes, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    disp_id,
                    user_id,
                    req.lot_id,
                    req.source_location,
                    req.destination_location,
                    dest_mkt_id,
                    round(req.dispatch_quantity, 4),
                    norm_unit,
                    norm_qtl,
                    req.planned_dispatch_date,
                    req.vehicle_details,
                    req.packaging_notes,
                    req.handling_notes,
                    req.status,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM marketplace_dispatch_notes WHERE id = ?", (disp_id,)).fetchone()
        return self._format_dispatch(row)

    def update_dispatch(
        self, dispatch_id: str, user_id: str, req: DispatchNoteUpdateRequest
    ) -> Optional[Dict[str, Any]]:
        with self.db.connect(write=True) as conn:
            cur = conn.execute(
                "SELECT * FROM marketplace_dispatch_notes WHERE id = ? AND user_id = ?",
                (dispatch_id, user_id),
            ).fetchone()
            if cur is None:
                return None

            dest_mkt = (
                str(req.destination_market_id).strip()
                if req.destination_market_id is not None
                else str(cur["destination_market_id"])
            )
            if dest_mkt:
                dest_mkt = self.ws.resolve_canonical_market(dest_mkt)["canonical_market_id"]

            next_qty = float(req.dispatch_quantity) if req.dispatch_quantity is not None else float(cur["dispatch_quantity"])
            if not math.isfinite(next_qty) or next_qty <= 0:
                raise ValueError("dispatch_quantity must be finite and > 0.")
            next_unit = normalize_mass_unit(req.quantity_unit if req.quantity_unit is not None else str(cur["quantity_unit"]))
            norm_qtl = convert_mass_to_quintals(next_qty, next_unit)
            next_date = (
                _clean_date(req.planned_dispatch_date, "planned_dispatch_date", allow_blank=False)
                if req.planned_dispatch_date is not None
                else str(cur["planned_dispatch_date"])
            )
            next_status = str(req.status).strip().upper() if req.status is not None else str(cur["status"])
            if next_status not in DISPATCH_STATUSES:
                raise ValueError(f"Dispatch status must be one of {list(DISPATCH_STATUSES)}")

            now_iso = datetime.now(timezone.utc).isoformat()
            conn.execute(
                """
                UPDATE marketplace_dispatch_notes
                SET source_location = ?, destination_location = ?, destination_market_id = ?,
                    dispatch_quantity = ?, quantity_unit = ?, normalized_quintals = ?,
                    planned_dispatch_date = ?, vehicle_details = ?, packaging_notes = ?,
                    handling_notes = ?, status = ?, updated_at = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    _clean_text(req.source_location, 160) if req.source_location is not None else str(cur["source_location"]),
                    _clean_text(req.destination_location, 160) if req.destination_location is not None else str(cur["destination_location"]),
                    dest_mkt,
                    round(next_qty, 4),
                    next_unit,
                    norm_qtl,
                    next_date,
                    _clean_text(req.vehicle_details, 200) if req.vehicle_details is not None else str(cur["vehicle_details"]),
                    _clean_text(req.packaging_notes, 200) if req.packaging_notes is not None else str(cur["packaging_notes"]),
                    _clean_text(req.handling_notes, 200) if req.handling_notes is not None else str(cur["handling_notes"]),
                    next_status,
                    now_iso,
                    dispatch_id,
                    user_id,
                ),
            )
            row = conn.execute("SELECT * FROM marketplace_dispatch_notes WHERE id = ?", (dispatch_id,)).fetchone()
        return self._format_dispatch(row)

    def delete_dispatch(self, dispatch_id: str, user_id: str) -> bool:
        with self.db.connect(write=True) as conn:
            cur = conn.execute("SELECT id FROM marketplace_dispatch_notes WHERE id = ? AND user_id = ?", (dispatch_id, user_id)).fetchone()
            if cur is None:
                return False
            conn.execute("DELETE FROM marketplace_dispatch_notes WHERE id = ? AND user_id = ?", (dispatch_id, user_id))
        return True

    @staticmethod
    def _format_dispatch(row: Any) -> Dict[str, Any]:
        return {
            "id": str(row["id"]),
            "lot_id": str(row["lot_id"]),
            "source_location": str(row["source_location"]),
            "destination_location": str(row["destination_location"]),
            "destination_market_id": str(row["destination_market_id"] or ""),
            "dispatch_quantity": float(row["dispatch_quantity"]),
            "quantity_unit": str(row["quantity_unit"]),
            "normalized_quintals": float(row["normalized_quintals"]),
            "planned_dispatch_date": str(row["planned_dispatch_date"]),
            "vehicle_details": str(row["vehicle_details"] or ""),
            "packaging_notes": str(row["packaging_notes"] or ""),
            "handling_notes": str(row["handling_notes"] or ""),
            "status": str(row["status"]),
            "document_classification": "INTERNAL_PREPARATION_DOCUMENT_NOT_OFFICIAL_ENAM",
            "disclaimer": "Internal dispatch preparation record only. Not an official e-NAM receipt, transit permit, invoice, or government document.",
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    # -------------------------------------------------------------------------
    # 3. Manual Buyer Offers & Honest Comparison
    # -------------------------------------------------------------------------

    def list_offers(self, user_id: str, *, lot_id: Optional[str] = None) -> List[Dict[str, Any]]:
        clauses = ["o.user_id = ?"]
        params: List[Any] = [user_id]
        if lot_id:
            clauses.append("o.lot_id = ?")
            params.append(lot_id)
        with self.db.connect(write=False) as conn:
            rows = conn.execute(
                f"""
                SELECT o.*, l.canonical_crop_id, l.variety, l.grade, l.canonical_market_id AS lot_market_id
                FROM marketplace_buyer_offers o
                JOIN marketplace_produce_lots l ON o.lot_id = l.id
                WHERE {' AND '.join(clauses)}
                ORDER BY o.updated_at DESC
                """,
                params,
            ).fetchall()
            # Preload user's complete logistics plan per lot if available
            logistics_rows = conn.execute(
                "SELECT * FROM marketplace_logistics_plans WHERE user_id = ? ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
        logistics_by_lot: Dict[str, Any] = {}
        for lr in logistics_rows:
            lid = str(lr["lot_id"])
            if lid not in logistics_by_lot:
                logistics_by_lot[lid] = lr
        return [self._format_offer(r, logistics_by_lot.get(str(r["lot_id"]))) for r in rows]

    def create_offer(self, user_id: str, req: BuyerOfferCreateRequest) -> Dict[str, Any]:
        ref_mkt_id = ""
        if req.reference_market_id:
            ref_mkt_id = self.ws.resolve_canonical_market(req.reference_market_id)["canonical_market_id"]

        norm_price_qtl = convert_price_to_per_quintal(req.offered_price, req.price_unit, scenario_currency=req.currency)
        norm_qty_unit = normalize_mass_unit(req.quantity_unit)
        norm_qtl = convert_mass_to_quintals(req.offered_quantity, norm_qty_unit)

        total_deductions = 0.0
        deductions_dump = []
        for d in req.deductions:
            amt = convert_amount_currency(d.amount, d.currency, req.currency)
            total_deductions += amt
            deductions_dump.append({"label": d.label, "amount": amt, "currency": req.currency})
        total_deductions = round(total_deductions, 2)

        offer_id = f"ofr_{uuid.uuid4().hex[:16]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db.connect(write=True) as conn:
            self._assert_lot_owned_in_conn(conn, req.lot_id, user_id)
            conn.execute(
                """
                INSERT INTO marketplace_buyer_offers (
                    id, user_id, lot_id, buyer_reference, offered_price, price_unit, currency,
                    normalized_price_per_quintal, offered_quantity, quantity_unit, normalized_quintals,
                    offer_date, valid_until, deductions_json, total_deductions, conditions_notes,
                    deductions_confirmed, reference_market_id, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    offer_id,
                    user_id,
                    req.lot_id,
                    req.buyer_reference,
                    round(req.offered_price, 2),
                    req.price_unit,
                    req.currency,
                    round(norm_price_qtl, 2),
                    round(req.offered_quantity, 4),
                    norm_qty_unit,
                    norm_qtl,
                    req.offer_date,
                    req.valid_until,
                    json.dumps(deductions_dump, separators=(",", ":")),
                    total_deductions,
                    req.conditions_notes,
                    1 if req.deductions_confirmed else 0,
                    ref_mkt_id,
                    req.status,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute(
                """
                SELECT o.*, l.canonical_crop_id, l.variety, l.grade, l.canonical_market_id AS lot_market_id
                FROM marketplace_buyer_offers o
                JOIN marketplace_produce_lots l ON o.lot_id = l.id
                WHERE o.id = ?
                """,
                (offer_id,),
            ).fetchone()
            log_row = conn.execute(
                "SELECT * FROM marketplace_logistics_plans WHERE user_id = ? AND lot_id = ? ORDER BY updated_at DESC LIMIT 1",
                (user_id, req.lot_id),
            ).fetchone()
        return self._format_offer(row, log_row)

    def delete_offer(self, offer_id: str, user_id: str) -> bool:
        with self.db.connect(write=True) as conn:
            cur = conn.execute("SELECT id FROM marketplace_buyer_offers WHERE id = ? AND user_id = ?", (offer_id, user_id)).fetchone()
            if cur is None:
                return False
            conn.execute("DELETE FROM marketplace_buyer_offers WHERE id = ? AND user_id = ?", (offer_id, user_id))
        return True

    def _format_offer(self, row: Any, logistics_row: Optional[Any]) -> Dict[str, Any]:
        norm_price = float(row["normalized_price_per_quintal"])
        norm_qtl = float(row["normalized_quintals"])
        gross_value = round(norm_price * norm_qtl, 2)
        total_ded = float(row["total_deductions"])
        ded_confirmed = bool(row["deductions_confirmed"])
        curr = str(row["currency"])

        has_complete_logistics = (
            logistics_row is not None
            and bool(logistics_row["costs_complete"])
            and str(logistics_row["currency"]) == curr
        )
        logistics_cost: Optional[float] = float(logistics_row["total_logistics_cost"]) if has_complete_logistics else None

        missing_for_net: List[str] = []
        if not ded_confirmed:
            missing_for_net.append("buyer_deductions_confirmation")
        if logistics_cost is None:
            missing_for_net.append("completed_logistics_cost_plan")

        net_realization: Optional[float] = (
            round(gross_value - total_ded - logistics_cost, 2)
            if (len(missing_for_net) == 0 and logistics_cost is not None)
            else None
        )

        # Look up verified historical AGMARKNET reference observation (never guaranteed price)
        mkt_ref = str(row["reference_market_id"] or row["lot_market_id"] or "")
        observed_ref = None
        price_diff_vs_observed: Optional[float] = None
        if mkt_ref:
            observed_ref = self.ws._get_latest_market_observation_summary(
                mkt_ref,
                crop_id=str(row["canonical_crop_id"]),
                variety=str(row["variety"] or ""),
                grade=str(row["grade"] or ""),
            )
            if observed_ref is not None and curr == "INR":
                price_diff_vs_observed = round(norm_price - float(observed_ref["modal_price"]), 2)

        return {
            "id": str(row["id"]),
            "lot_id": str(row["lot_id"]),
            "buyer_reference": str(row["buyer_reference"]),
            "source_classification": "MANUAL_USER_ENTERED_OFFER_UNVERIFIED",
            "offered_price": float(row["offered_price"]),
            "price_unit": str(row["price_unit"]),
            "currency": curr,
            "normalized_price_per_quintal": norm_price,
            "offered_quantity": float(row["offered_quantity"]),
            "quantity_unit": str(row["quantity_unit"]),
            "normalized_quintals": norm_qtl,
            "offer_date": str(row["offer_date"]),
            "valid_until": str(row["valid_until"] or ""),
            "deductions": json.loads(row["deductions_json"] or "[]"),
            "total_deductions": total_ded,
            "deductions_confirmed": ded_confirmed,
            "conditions_notes": str(row["conditions_notes"] or ""),
            "reference_market_id": mkt_ref,
            "observed_market_benchmark": observed_ref,
            "price_diff_vs_observed_inr_quintal": price_diff_vs_observed,
            "gross_offer_value": gross_value,
            "applied_logistics_cost": logistics_cost,
            "estimated_net_realization": net_realization,
            "net_realization_status": "ESTIMATED_USER_INPUTS" if net_realization is not None else "WITHHELD_INCOMPLETE_COSTS",
            "missing_cost_requirements": missing_for_net,
            "status": str(row["status"]),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    # -------------------------------------------------------------------------
    # 4. Logistics Cost Plans
    # -------------------------------------------------------------------------

    def list_logistics_plans(self, user_id: str, *, lot_id: Optional[str] = None) -> List[Dict[str, Any]]:
        clauses = ["user_id = ?"]
        params: List[Any] = [user_id]
        if lot_id:
            clauses.append("lot_id = ?")
            params.append(lot_id)
        with self.db.connect(write=False) as conn:
            rows = conn.execute(
                f"SELECT * FROM marketplace_logistics_plans WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC",
                params,
            ).fetchall()
        return [self._format_logistics(r) for r in rows]

    def create_logistics_plan(self, user_id: str, req: LogisticsPlanCreateRequest) -> Dict[str, Any]:
        total = 0.0
        lines = []
        for item in req.costs:
            amt = convert_amount_currency(item.amount, item.currency, req.currency)
            total += amt
            lines.append({"category": item.category, "description": item.description, "amount": amt, "currency": req.currency})
        total = round(total, 2)

        plan_id = f"logp_{uuid.uuid4().hex[:16]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db.connect(write=True) as conn:
            self._assert_lot_owned_in_conn(conn, req.lot_id, user_id)
            conn.execute(
                """
                INSERT INTO marketplace_logistics_plans (
                    id, user_id, lot_id, title, currency, costs_json, total_logistics_cost,
                    costs_complete, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    plan_id,
                    user_id,
                    req.lot_id,
                    req.title,
                    req.currency,
                    json.dumps(lines, separators=(",", ":")),
                    total,
                    1 if req.costs_complete else 0,
                    req.notes,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM marketplace_logistics_plans WHERE id = ?", (plan_id,)).fetchone()
        return self._format_logistics(row)

    def delete_logistics_plan(self, plan_id: str, user_id: str) -> bool:
        with self.db.connect(write=True) as conn:
            cur = conn.execute("SELECT id FROM marketplace_logistics_plans WHERE id = ? AND user_id = ?", (plan_id, user_id)).fetchone()
            if cur is None:
                return False
            conn.execute("DELETE FROM marketplace_logistics_plans WHERE id = ? AND user_id = ?", (plan_id, user_id))
        return True

    @staticmethod
    def _format_logistics(row: Any) -> Dict[str, Any]:
        return {
            "id": str(row["id"]),
            "lot_id": str(row["lot_id"]),
            "title": str(row["title"]),
            "currency": str(row["currency"]),
            "costs": json.loads(row["costs_json"] or "[]"),
            "total_logistics_cost": float(row["total_logistics_cost"]),
            "costs_complete": bool(row["costs_complete"]),
            "source_classification": "USER_ENTERED_LOGISTICS_ESTIMATE",
            "notes": str(row["notes"] or ""),
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    # -------------------------------------------------------------------------
    # 5. Warehouse Preparation Plans
    # -------------------------------------------------------------------------

    def list_warehouse_plans(self, user_id: str, *, lot_id: Optional[str] = None) -> List[Dict[str, Any]]:
        clauses = ["user_id = ?"]
        params: List[Any] = [user_id]
        if lot_id:
            clauses.append("lot_id = ?")
            params.append(lot_id)
        with self.db.connect(write=False) as conn:
            rows = conn.execute(
                f"SELECT * FROM marketplace_warehouse_plans WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC",
                params,
            ).fetchall()
        return [self._format_warehouse(r) for r in rows]

    def create_warehouse_plan(self, user_id: str, req: WarehousePlanCreateRequest) -> Dict[str, Any]:
        norm_unit = normalize_mass_unit(req.quantity_unit)
        norm_qtl = convert_mass_to_quintals(req.planned_quantity, norm_unit)
        wh_id = f"whp_{uuid.uuid4().hex[:16]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with self.db.connect(write=True) as conn:
            self._assert_lot_owned_in_conn(conn, req.lot_id, user_id)
            conn.execute(
                """
                INSERT INTO marketplace_warehouse_plans (
                    id, user_id, lot_id, warehouse_name, warehouse_location, planned_quantity,
                    quantity_unit, normalized_quintals, duration_days, storage_conditions,
                    estimated_charge, currency, charge_basis, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    wh_id,
                    user_id,
                    req.lot_id,
                    req.warehouse_name,
                    req.warehouse_location,
                    round(req.planned_quantity, 4),
                    norm_unit,
                    norm_qtl,
                    int(req.duration_days),
                    req.storage_conditions,
                    round(float(req.estimated_charge), 2) if req.estimated_charge is not None else None,
                    req.currency,
                    req.charge_basis,
                    req.status,
                    now_iso,
                    now_iso,
                ),
            )
            row = conn.execute("SELECT * FROM marketplace_warehouse_plans WHERE id = ?", (wh_id,)).fetchone()
        return self._format_warehouse(row)

    def delete_warehouse_plan(self, plan_id: str, user_id: str) -> bool:
        with self.db.connect(write=True) as conn:
            cur = conn.execute("SELECT id FROM marketplace_warehouse_plans WHERE id = ? AND user_id = ?", (plan_id, user_id)).fetchone()
            if cur is None:
                return False
            conn.execute("DELETE FROM marketplace_warehouse_plans WHERE id = ? AND user_id = ?", (plan_id, user_id))
        return True

    @staticmethod
    def _format_warehouse(row: Any) -> Dict[str, Any]:
        return {
            "id": str(row["id"]),
            "lot_id": str(row["lot_id"]),
            "warehouse_name": str(row["warehouse_name"]),
            "warehouse_location": str(row["warehouse_location"] or ""),
            "planned_quantity": float(row["planned_quantity"]),
            "quantity_unit": str(row["quantity_unit"]),
            "normalized_quintals": float(row["normalized_quintals"]),
            "duration_days": int(row["duration_days"]),
            "storage_conditions": str(row["storage_conditions"] or ""),
            "estimated_charge": float(row["estimated_charge"]) if row["estimated_charge"] is not None else None,
            "currency": str(row["currency"]),
            "charge_basis": str(row["charge_basis"] or ""),
            "status": str(row["status"]),
            "directory_provenance": "USER_ENTERED_NOT_WDRA_VERIFIED_DIRECTORY",
            "disclaimer": "User-entered warehouse preparation record. WDRA registration, live capacity, and assaying availability are not verified by AgroPulse.",
            "created_at": str(row["created_at"]),
            "updated_at": str(row["updated_at"]),
        }

    # -------------------------------------------------------------------------
    # Unified Preparation Overview
    # -------------------------------------------------------------------------

    def get_prep_overview(self, user_id: str, *, include_archived: bool = False) -> Dict[str, Any]:
        lots = self.list_lots(user_id, include_archived=include_archived)
        dispatches = self.list_dispatches(user_id)
        offers = self.list_offers(user_id)
        logistics = self.list_logistics_plans(user_id)
        warehouses = self.list_warehouse_plans(user_id)
        return {
            "system_classification": "INTERNAL_PRE_MANDI_PREPARATION_NOT_OFFICIAL_ENAM",
            "directory_status": "WDRA_AND_MANDI_SLOT_DIRECTORIES_UNAVAILABLE_USER_INPUT_ONLY",
            "lots": lots,
            "dispatches": dispatches,
            "offers": offers,
            "logistics_plans": logistics,
            "warehouse_plans": warehouses,
        }
