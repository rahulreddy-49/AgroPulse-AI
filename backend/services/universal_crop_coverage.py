from datetime import datetime, timezone
from enum import Enum
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from services.crop_registry import CanonicalCrop, CropRegistry, crop_registry
from services.market_repository import MarketRepository


class UniversalCropStatus(str, Enum):
    NOT_SCANNED = "NOT_SCANNED"
    SOURCE_AVAILABLE = "SOURCE_AVAILABLE"
    COLLECTION_PENDING = "COLLECTION_PENDING"
    COLLECTION_IN_PROGRESS = "COLLECTION_IN_PROGRESS"
    PARTIALLY_COLLECTED = "PARTIALLY_COLLECTED"
    COLLECTION_COMPLETE_FOR_SCOPE = "COLLECTION_COMPLETE_FOR_SCOPE"
    NO_SOURCE_DATA_FOUND = "NO_SOURCE_DATA_FOUND"
    NEEDS_MAPPING_REVIEW = "NEEDS_MAPPING_REVIEW"
    SOURCE_QUERY_FAILED = "SOURCE_QUERY_FAILED"


PRIORITY_A_CROP_IDS: Tuple[str, ...] = (
    "pigeonpea_tur",
    "groundnut",
    "green_gram_moong",
    "soybean",
    "rice",
    "maize",
    "potato",
    "turmeric",
    "radish",
    "chickpea_chana",
    "cassava",
)

PRIORITY_C_CROP_IDS: Tuple[str, ...] = ("wheat",)


def classify_ml_readiness(
    obs_count: int,
    distinct_dates: int,
    distinct_months: int,
    pairs_ge5_dates: int,
    mapping_status: str,
) -> str:
    if mapping_status != "verified":
        return "NOT_READY"
    if obs_count >= 1000 and distinct_dates >= 60 and distinct_months >= 6 and pairs_ge5_dates >= 20:
        return "TRAINING_READY"
    if obs_count >= 200 and distinct_dates >= 15 and distinct_months >= 3 and pairs_ge5_dates >= 5:
        return "PILOT_READY"
    if obs_count >= 20 and distinct_dates >= 3:
        return "EXPLORATORY"
    return "NOT_READY"


def _assign_priority_tier(crop: CanonicalCrop) -> str:
    if crop.crop_id in PRIORITY_A_CROP_IDS:
        return "Priority A"
    if crop.crop_id in PRIORITY_C_CROP_IDS:
        return "Priority C"
    if crop.mapping_status == "verified":
        return "Priority B"
    return "Deferred / Review"


def _derive_collection_status(
    *,
    crop: CanonicalCrop,
    obs_count: int,
    complete_parts: int,
    partial_parts: int,
    failed_parts: int,
    empty_source_parts: int,
    planned_pending: bool = False,
) -> str:
    if crop.mapping_status != "verified":
        return UniversalCropStatus.NEEDS_MAPPING_REVIEW.value
    if partial_parts > 0:
        return UniversalCropStatus.PARTIALLY_COLLECTED.value if obs_count > 0 else UniversalCropStatus.COLLECTION_IN_PROGRESS.value
    if obs_count > 0:
        if complete_parts > 0 and partial_parts == 0 and failed_parts == 0:
            return UniversalCropStatus.PARTIALLY_COLLECTED.value
        return UniversalCropStatus.PARTIALLY_COLLECTED.value
    if failed_parts > 0 and complete_parts == 0:
        return UniversalCropStatus.SOURCE_QUERY_FAILED.value
    if empty_source_parts > 0 and obs_count == 0 and complete_parts == empty_source_parts:
        return UniversalCropStatus.NO_SOURCE_DATA_FOUND.value
    if planned_pending:
        return UniversalCropStatus.COLLECTION_PENDING.value
    return UniversalCropStatus.NOT_SCANNED.value


class UniversalCropCoverageService:
    """
    Universal, registry-driven crop coverage matrix builder.
    Accounts for ALL registered canonical crops across every category without hardcoded exclusion.
    """

    def __init__(
        self,
        repository: Optional[MarketRepository] = None,
        *,
        crops: CropRegistry = crop_registry,
    ):
        self.repository = repository or MarketRepository()
        self.crops = crops

    def build_matrix(
        self,
        *,
        country_name: str = "India",
        country_iso2: str = "IN",
        planned_crop_ids: Optional[set[str]] = None,
        discovered_available_crop_ids: Optional[set[str]] = None,
    ) -> dict:
        all_crops = self.crops.get_all_crops()
        planned_ids = planned_crop_ids or set()
        source_avail_ids = discovered_available_crop_ids or set()

        crop_obs: Dict[str, dict] = {}
        pair_dates: Dict[Tuple[str, str, str], set[str]] = {}
        unmapped_rows: Dict[str, dict] = {}

        with self.repository._connect() as conn:
            obs_rows = conn.execute(
                """
                SELECT
                    arrival_date,
                    state,
                    district,
                    market,
                    commodity,
                    canonical_crop_id,
                    modal_price
                FROM market_observations
                WHERE verification_status = 'verified_official'
                """
            ).fetchall()

            part_rows = conn.execute(
                """
                SELECT
                    commodity_filter,
                    status,
                    api_total,
                    fetched_count,
                    inserted_count
                FROM collection_partitions
                """
            ).fetchall()

            quar_rows = conn.execute(
                """
                SELECT commodity, COUNT(*) AS cnt
                FROM quarantined_records
                GROUP BY commodity
                """
            ).fetchall()

        quar_by_crop: Dict[str, int] = {}
        for qr in quar_rows:
            q_res = self.crops.resolve_agmarknet_commodity(str(qr["commodity"] or ""))
            q_crop = q_res.get("crop")
            if q_crop is not None:
                quar_by_crop[q_crop.crop_id] = quar_by_crop.get(q_crop.crop_id, 0) + int(qr["cnt"])

        for r in obs_rows:
            cid = r["canonical_crop_id"]
            dt = str(r["arrival_date"])
            st = str(r["state"])
            mkt = str(r["market"])
            dist = str(r["district"])
            comm = str(r["commodity"])
            mp = float(r["modal_price"])

            if not cid:
                entry = unmapped_rows.setdefault(
                    comm,
                    {
                        "commodity": comm,
                        "registry_resolution": self.crops.resolve_agmarknet_commodity(comm).get("status"),
                        "observations": 0,
                        "dates": set(),
                        "states": set(),
                    },
                )
                entry["observations"] += 1
                entry["dates"].add(dt)
                entry["states"].add(st)
                continue

            agg = crop_obs.setdefault(
                cid,
                {
                    "observations": 0,
                    "dates": set(),
                    "months": set(),
                    "years": set(),
                    "states": set(),
                    "districts": set(),
                    "markets": set(),
                    "source_commodities": set(),
                    "min_modal": mp,
                    "max_modal": mp,
                },
            )
            agg["observations"] += 1
            agg["dates"].add(dt)
            agg["months"].add(dt[:7])
            agg["years"].add(dt[:4])
            agg["states"].add(st)
            agg["districts"].add((st, dist))
            agg["markets"].add((st, dist, mkt))
            agg["source_commodities"].add(comm)
            agg["min_modal"] = min(agg["min_modal"], mp)
            agg["max_modal"] = max(agg["max_modal"], mp)
            pair_dates.setdefault((cid, st, mkt), set()).add(dt)

        pair_depth_by_crop: Dict[str, int] = {}
        for (cid, _st, _mkt), dt_set in pair_dates.items():
            if len(dt_set) >= 5:
                pair_depth_by_crop[cid] = pair_depth_by_crop.get(cid, 0) + 1

        # Index collection partitions back to canonical crop_ids
        parts_by_crop: Dict[str, dict] = {}
        for p in part_rows:
            cm_f = str(p["commodity_filter"] or "").strip()
            if not cm_f:
                continue
            res = self.crops.resolve_agmarknet_commodity(cm_f)
            c_obj = res.get("crop")
            if not c_obj:
                continue
            p_agg = parts_by_crop.setdefault(
                c_obj.crop_id,
                {"total": 0, "complete": 0, "partial": 0, "failed": 0, "empty": 0},
            )
            p_agg["total"] += 1
            pst = str(p["status"] or "")
            if pst == "complete":
                p_agg["complete"] += 1
                if int(p["fetched_count"] or 0) == 0 and int(p["api_total"] or 0) == 0:
                    p_agg["empty"] += 1
            elif pst == "partial":
                p_agg["partial"] += 1
            elif pst == "failed":
                p_agg["failed"] += 1

        matrix_rows: List[dict] = []
        status_counts: Dict[str, int] = {st.value: 0 for st in UniversalCropStatus}
        readiness_counts: Dict[str, int] = {
            "TRAINING_READY": 0,
            "PILOT_READY": 0,
            "EXPLORATORY": 0,
            "NOT_READY": 0,
        }
        tier_counts: Dict[str, int] = {}

        for crop in all_crops:
            agg = crop_obs.get(crop.crop_id)
            p_agg = parts_by_crop.get(crop.crop_id, {"total": 0, "complete": 0, "partial": 0, "failed": 0, "empty": 0})
            obs_n = agg["observations"] if agg else 0
            dates_n = len(agg["dates"]) if agg else 0
            months_n = len(agg["months"]) if agg else 0
            pairs_ge5 = pair_depth_by_crop.get(crop.crop_id, 0)

            coll_status = _derive_collection_status(
                crop=crop,
                obs_count=obs_n,
                complete_parts=p_agg["complete"],
                partial_parts=p_agg["partial"],
                failed_parts=p_agg["failed"],
                empty_source_parts=p_agg["empty"],
                planned_pending=(crop.crop_id in planned_ids),
            )
            if coll_status == UniversalCropStatus.NOT_SCANNED.value and (
                crop.crop_id in source_avail_ids
                or ("35985678" in crop.provenance and bool(crop.official_agmarknet_names))
            ):
                coll_status = UniversalCropStatus.SOURCE_AVAILABLE.value

            readiness = classify_ml_readiness(
                obs_n, dates_n, months_n, pairs_ge5, crop.mapping_status
            )
            tier = _assign_priority_tier(crop)

            status_counts[coll_status] = status_counts.get(coll_status, 0) + 1
            readiness_counts[readiness] = readiness_counts.get(readiness, 0) + 1
            tier_counts[tier] = tier_counts.get(tier, 0) + 1

            sorted_dates = sorted(agg["dates"]) if agg else []
            matrix_rows.append(
                {
                    "country_iso2": country_iso2,
                    "country_name": country_name,
                    "crop_id": crop.crop_id,
                    "display_name": crop.display_name,
                    "category": crop.category,
                    "priority_tier": tier,
                    "mapping_status": crop.mapping_status,
                    "classification": crop.classification,
                    "mapping_confidence": crop.mapping_confidence,
                    "collection_status": coll_status,
                    "ml_readiness": readiness,
                    "aliases": list(crop.aliases),
                    "local_names": list(crop.local_names),
                    "official_agmarknet_names": list(crop.official_agmarknet_names),
                    "accepted_units": list(crop.accepted_units),
                    "provenance": crop.provenance,
                    "evidence_note": crop.evidence_note,
                    "total_observations": obs_n,
                    "quarantined_observations": quar_by_crop.get(crop.crop_id, 0),
                    "distinct_dates": dates_n,
                    "distinct_months": months_n,
                    "distinct_years": len(agg["years"]) if agg else 0,
                    "distinct_states": len(agg["states"]) if agg else 0,
                    "states_observed": sorted(agg["states"]) if agg else [],
                    "distinct_districts": len(agg["districts"]) if agg else 0,
                    "distinct_markets": len(agg["markets"]) if agg else 0,
                    "longitudinal_pairs_ge5_dates": pairs_ge5,
                    "earliest_date": sorted_dates[0] if sorted_dates else None,
                    "latest_date": sorted_dates[-1] if sorted_dates else None,
                    "min_modal_price": agg["min_modal"] if agg else None,
                    "max_modal_price": agg["max_modal"] if agg else None,
                    "price_unit": crop.price_unit,
                    "partitions_tracked": p_agg,
                    "observed_source_commodities": sorted(agg["source_commodities"]) if agg else [],
                }
            )

        unmapped_summary = [
            {
                "commodity": v["commodity"],
                "registry_resolution": v["registry_resolution"],
                "observations": v["observations"],
                "distinct_dates": len(v["dates"]),
                "distinct_states": len(v["states"]),
            }
            for v in sorted(unmapped_rows.values(), key=lambda x: (-x["observations"], x["commodity"]))
        ]

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "country_scope": {"country_iso2": country_iso2, "country_name": country_name},
            "total_canonical_crops": len(all_crops),
            "categories_count": len(self.crops.get_summary()["categories"]),
            "crops_with_observations": sum(1 for r in matrix_rows if r["total_observations"] > 0),
            "crops_zero_observations": sum(1 for r in matrix_rows if r["total_observations"] == 0),
            "collection_status_counts": status_counts,
            "ml_readiness_counts": readiness_counts,
            "priority_tier_counts": tier_counts,
            "unmapped_source_commodities": unmapped_summary,
            "crops": matrix_rows,
        }

