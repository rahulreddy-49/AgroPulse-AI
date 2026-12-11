from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import json
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from services.crop_registry import CropRegistry, crop_registry
from services.mandi_registry import MandiRegistry, mandi_registry


DEFAULT_MAX_REASONABLE_PRICE_INR = 250_000.0
MAX_INTRADAY_SPREAD_RATIO = 20.0


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def parse_market_date(value: Any, reference_date: Optional[date] = None) -> date:
    """Strictly parse DD/MM/YYYY or ISO YYYY-MM-DD market arrival dates and reject future dates."""
    raw = normalize_text(value)
    if not raw:
        raise ValueError("Missing arrival_date")

    parsed: Optional[date] = None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(raw, fmt).date()
            break
        except ValueError:
            continue

    if parsed is None:
        raise ValueError(f"Invalid arrival_date format '{raw}' (expected DD/MM/YYYY or YYYY-MM-DD)")

    today = reference_date or datetime.now(timezone.utc).date()
    if parsed > today:
        raise ValueError(f"Future arrival_date rejected: {parsed.isoformat()} > {today.isoformat()}")

    return parsed


def parse_positive_finite_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"Missing or invalid numeric field '{field_name}'")

    if isinstance(value, str):
        cleaned = value.strip().replace(",", "")
        if not cleaned:
            raise ValueError(f"Empty numeric field '{field_name}'")
        try:
            num = float(cleaned)
        except ValueError as exc:
            raise ValueError(f"Non-numeric value for '{field_name}': {value!r}") from exc
    else:
        try:
            num = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid numeric field '{field_name}': {value!r}") from exc

    if not math.isfinite(num) or num <= 0.0:
        raise ValueError(f"Field '{field_name}' must be finite and > 0 (got {num})")
    return round(num, 2)


@dataclass
class ValidatedMarketRecord:
    arrival_date: str
    state: str
    district: str
    market: str
    commodity: str
    variety: str
    grade: str
    canonical_crop_id: Optional[str]
    canonical_market_id: Optional[str]
    min_price: float
    max_price: float
    modal_price: float
    price_unit: str
    source_dataset_id: str
    source_name: str
    verification_status: str
    raw_payload_json: str

    @property
    def composite_key(self) -> Tuple[str, str, str, str, str, str, str]:
        return (
            self.arrival_date,
            self.state.lower(),
            self.district.lower(),
            self.market.lower(),
            self.commodity.lower(),
            self.variety.lower(),
            self.grade.lower(),
        )


@dataclass
class QuarantinedMarketRecord:
    arrival_date: str
    state: str
    district: str
    market: str
    commodity: str
    reason: str
    source_dataset_id: str
    raw_payload_json: str


@dataclass
class RejectedMarketRecord:
    arrival_date: Optional[str]
    state: Optional[str]
    district: Optional[str]
    market: Optional[str]
    commodity: Optional[str]
    reason: str
    source_dataset_id: str
    raw_payload_json: str


@dataclass
class BatchValidationResult:
    accepted: List[ValidatedMarketRecord] = field(default_factory=list)
    quarantined: List[QuarantinedMarketRecord] = field(default_factory=list)
    rejected: List[RejectedMarketRecord] = field(default_factory=list)
    rejected_reasons: List[str] = field(default_factory=list)
    unmapped_mandis: List[dict] = field(default_factory=list)
    duplicate_in_batch_count: int = 0
    out_of_range_count: int = 0

    @property
    def accepted_count(self) -> int:
        return len(self.accepted)

    @property
    def quarantined_count(self) -> int:
        return len(self.quarantined)

    @property
    def rejected_count(self) -> int:
        return len(self.rejected_reasons)


def validate_record(
    raw_record: Dict[str, Any],
    *,
    source_dataset_id: str,
    source_name: str,
    verification_status: str = "verified_official",
    reference_date: Optional[date] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    crops: CropRegistry = crop_registry,
    mandis: MandiRegistry = mandi_registry,
    max_reasonable_price: float = DEFAULT_MAX_REASONABLE_PRICE_INR,
    commodity_median_ref: Optional[float] = None,
) -> Tuple[str, Optional[ValidatedMarketRecord], Optional[QuarantinedMarketRecord], Optional[str], Optional[dict]]:
    """
    Validate and normalize a single market price observation without inventing missing values.
    Returns (outcome, valid_record, quarantined_record, reject_reason, unmapped_mandi_info)
    where outcome is 'accepted' | 'quarantined' | 'rejected' | 'out_of_range'.
    """
    if not isinstance(raw_record, dict):
        return ("rejected", None, None, "Record must be a JSON object/dict", None)

    raw_json = json.dumps(raw_record, ensure_ascii=False, default=str)

    # Support standard data.gov.in lowercase and AGMARKNET TitleCase/CamelCase headers without fabricating values
    def _pick(*keys: str) -> Any:
        lowered = {str(k).strip().lower(): v for k, v in raw_record.items()}
        for k in keys:
            if k in lowered and lowered[k] is not None and str(lowered[k]).strip() != "":
                return lowered[k]
        return None

    state = normalize_text(_pick("state"))
    district = normalize_text(_pick("district"))
    market = normalize_text(_pick("market"))
    commodity = normalize_text(_pick("commodity"))
    variety = normalize_text(_pick("variety")) or "Unspecified"
    grade = normalize_text(_pick("grade")) or "Unspecified"

    missing = [
        name
        for name, val in (
            ("state", state),
            ("district", district),
            ("market", market),
            ("commodity", commodity),
        )
        if not val
    ]
    if missing:
        return ("rejected", None, None, f"Missing required text fields: {', '.join(missing)}", None)

    try:
        parsed_date = parse_market_date(_pick("arrival_date", "date"), reference_date=reference_date)
    except ValueError as exc:
        return ("rejected", None, None, str(exc), None)

    if date_from is not None and parsed_date < date_from:
        return ("out_of_range", None, None, f"Arrival date {parsed_date.isoformat()} < {date_from.isoformat()}", None)
    if date_to is not None and parsed_date > date_to:
        return ("out_of_range", None, None, f"Arrival date {parsed_date.isoformat()} > {date_to.isoformat()}", None)

    try:
        min_price = parse_positive_finite_float(_pick("min_price", "min price"), "min_price")
        max_price = parse_positive_finite_float(_pick("max_price", "max price"), "max_price")
        modal_price = parse_positive_finite_float(_pick("modal_price", "modal price"), "modal_price")
    except ValueError as exc:
        return ("rejected", None, None, str(exc), None)

    if not (0.0 < min_price <= modal_price <= max_price):
        return (
            "rejected",
            None,
            None,
            f"Invalid price ordering (expected 0 < min <= modal <= max; got min={min_price}, modal={modal_price}, max={max_price})",
            None,
        )

    crop_match = crops.resolve_agmarknet_commodity(commodity)
    canonical_crop = crop_match.get("crop")
    canonical_crop_id = canonical_crop.crop_id if canonical_crop else None
    price_unit = canonical_crop.price_unit if canonical_crop and canonical_crop.price_unit != "unknown" else "INR/quintal"

    mandi_match = mandis.resolve_mandi(state=state, district=district, market=market, country="India")
    canonical_market_id = mandi_match.mandi.market_id if mandi_match.mandi else None
    unmapped_info = None
    if mandi_match.status != "matched":
        unmapped_info = {
            "country": "India",
            "state": state,
            "district": district,
            "market": market,
            "reason": mandi_match.reason or mandi_match.status,
        }

    # Outlier quarantine checks: flag rather than silently deleting suspicious rows
    quarantine_reason: Optional[str] = None
    if max_price > max_reasonable_price:
        quarantine_reason = f"Price exceeds ceiling threshold ({max_price} > {max_reasonable_price} INR/qtl)"
    elif max_price > min_price * MAX_INTRADAY_SPREAD_RATIO:
        quarantine_reason = (
            f"Suspicious intraday spread ({min_price} to {max_price}; ratio > {MAX_INTRADAY_SPREAD_RATIO}x)"
        )
    elif commodity_median_ref and commodity_median_ref > 0:
        if modal_price > commodity_median_ref * 8.0 or modal_price < commodity_median_ref * 0.125:
            quarantine_reason = (
                f"Modal price outlier ({modal_price}) vs commodity reference median ({commodity_median_ref})"
            )

    if quarantine_reason:
        q_rec = QuarantinedMarketRecord(
            arrival_date=parsed_date.isoformat(),
            state=state,
            district=district,
            market=market,
            commodity=commodity,
            reason=quarantine_reason,
            source_dataset_id=source_dataset_id,
            raw_payload_json=raw_json,
        )
        return ("quarantined", None, q_rec, None, unmapped_info)

    valid_rec = ValidatedMarketRecord(
        arrival_date=parsed_date.isoformat(),
        state=state,
        district=district,
        market=market,
        commodity=commodity,
        variety=variety,
        grade=grade,
        canonical_crop_id=canonical_crop_id,
        canonical_market_id=canonical_market_id,
        min_price=min_price,
        max_price=max_price,
        modal_price=modal_price,
        price_unit=price_unit,
        source_dataset_id=source_dataset_id,
        source_name=source_name,
        verification_status=verification_status,
        raw_payload_json=raw_json,
    )
    return ("accepted", valid_rec, None, None, unmapped_info)


def _build_rejected_record(
    raw_record: Any,
    *,
    reason: str,
    source_dataset_id: str,
) -> RejectedMarketRecord:
    if isinstance(raw_record, dict):
        lowered = {str(k).strip().lower(): v for k, v in raw_record.items()}
        arr = normalize_text(lowered.get("arrival_date") or lowered.get("date")) or None
        st = normalize_text(lowered.get("state")) or None
        dist = normalize_text(lowered.get("district")) or None
        mkt = normalize_text(lowered.get("market")) or None
        comm = normalize_text(lowered.get("commodity")) or None
    else:
        arr = st = dist = mkt = comm = None
    return RejectedMarketRecord(
        arrival_date=arr,
        state=st,
        district=dist,
        market=mkt,
        commodity=comm,
        reason=reason,
        source_dataset_id=source_dataset_id,
        raw_payload_json=json.dumps(raw_record, ensure_ascii=False, default=str),
    )


def validate_batch(
    raw_records: Sequence[Dict[str, Any]],
    *,
    source_dataset_id: str,
    source_name: str,
    verification_status: str = "verified_official",
    reference_date: Optional[date] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    crops: CropRegistry = crop_registry,
    mandis: MandiRegistry = mandi_registry,
) -> BatchValidationResult:
    result = BatchValidationResult()
    seen_keys: set[Tuple[str, str, str, str, str, str, str]] = set()

    for raw in raw_records:
        outcome, valid_rec, q_rec, reject_reason, unmapped_info = validate_record(
            raw,
            source_dataset_id=source_dataset_id,
            source_name=source_name,
            verification_status=verification_status,
            reference_date=reference_date,
            date_from=date_from,
            date_to=date_to,
            crops=crops,
            mandis=mandis,
        )
        if unmapped_info:
            result.unmapped_mandis.append(unmapped_info)
        if outcome == "out_of_range":
            result.out_of_range_count += 1
        elif outcome == "rejected" and reject_reason:
            result.rejected_reasons.append(reject_reason)
            result.rejected.append(
                _build_rejected_record(
                    raw,
                    reason=reject_reason,
                    source_dataset_id=source_dataset_id,
                )
            )
        elif outcome == "quarantined" and q_rec:
            result.quarantined.append(q_rec)
        elif outcome == "accepted" and valid_rec:
            key = valid_rec.composite_key
            if key in seen_keys:
                result.duplicate_in_batch_count += 1
            else:
                seen_keys.add(key)
                result.accepted.append(valid_rec)

    return result

